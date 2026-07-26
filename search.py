import os
import time
import hashlib
import base58
import sys
from concurrent.futures import ThreadPoolExecutor
from coincurve import PublicKey
from Crypto.Hash import RIPEMD160

# 1. Konfigurasi Path Utama
folder_path = os.path.join(os.getcwd(), 'search')
address_file = os.path.join(folder_path, 'address.txt')
range_file = os.path.join(folder_path, 'range.txt')
output_file = os.path.join(folder_path, 'FOUND.txt')

if not os.path.exists(folder_path):
    os.makedirs(folder_path)

# 2. Muat Alamat ke RAM
if not os.path.exists(address_file):
    with open(address_file, 'w') as f:
        f.write("1PMyXv6vJD7w7Xv7W6k2kRRi1L7uu86t1p\n")
    print(f"⚠️ Berkas 'address.txt' tidak ditemukan. Membuat contoh otomatis.")

print("Memuat database alamat ke RAM...")
with open(address_file, 'r') as f:
    target_addresses = set(line.strip() for line in f if line.strip())
print(f"Berhasil mengunci {len(target_addresses):,} alamat di RAM.")

# 3. Fungsi Membaca Konfigurasi Range (Hanya Membaca Read-Only)
def load_range_config():
    """Membaca Baris 1 (Start) dan Baris 2 (End) dari range.txt secara read-only"""
    default_start = int("40000003701e7973c0", 16)
    default_end = int("ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff", 16)
    
    if os.path.exists(range_file):
        try:
            with open(range_file, 'r') as f:
                lines = [line.strip().replace(" ", "").replace("0x", "") for line in f if line.strip()]
            
            if len(lines) >= 2:
                start_int = int(lines[0], 16)
                end_int = int(lines[1], 16)
                print(f"⏳ Berhasil memuat konfigurasi rentang statis dari range.txt.")
                return start_int, end_int
            elif len(lines) == 1:
                start_int = int(lines[0], 16)
                print(f"⚠️ range.txt hanya memiliki 1 baris. Menggunakan end range default.")
                return start_int, default_end
        except Exception as e:
            print(f"⚠️ Gagal membaca range.txt ({e}). Menggunakan range default.")
            
    # Jika file belum ada, buat baru sebagai template acuan awal saja
    print(f"✨ range.txt belum ada. Membuat berkas baru dengan template 2 baris.")
    with open(range_file, 'w') as f:
        f.write("400000000000000000\n4000000000018CBA80")
    return int("400000000000000000", 16), int("4000000000018CBA80", 16)

# Inisialisasi Range Batas
current_priv_int, END_INT = load_range_config()

print(f"🚀 MENJALANKAN MODE BERURUTAN (SEQUENTIAL - CPU PARALEL)")
print(f"📐 Titik Mulai Target : {hex(current_priv_int).replace('0x', '')}")
print(f"📐 Rentang Akhir Batas : {hex(END_INT).replace('0x', '')}")

# 4. Fungsi Kriptografi
def sha256(data):
    return hashlib.sha256(data).digest()

def ripemd160(data):
    h = RIPEMD160.new()
    h.update(data)
    return h.digest()

def process_single_key(priv_int, target_addresses, output_file):
    try:
        priv_bytes = priv_int.to_bytes(32, byteorder='big')
        pub_key_obj = PublicKey.from_valid_secret(priv_bytes)
        
        for comp in [True, False]:
            pub = pub_key_obj.format(compressed=comp)
            h160 = ripemd160(sha256(pub))
            
            # Legacy Format
            vh160 = b'\x00' + h160
            checksum = sha256(sha256(vh160))[:4]
            addr_legacy = base58.b58encode(vh160 + checksum).decode('utf-8')
            
            if addr_legacy in target_addresses:
                res = f"\n\n🎉 FOUND! [Legacy] Address: {addr_legacy} | Private Key (Hex): {priv_bytes.hex()}\n"
                print(res)
                with open(output_file, 'a') as f:
                    f.write(res)
            
            # Nested SegWit Format
            redeem_script = b'\x00\x14' + h160
            h160_p2sh = ripemd160(sha256(redeem_script))
            vh160_p2sh = b'\x05' + h160_p2sh
            checksum_p2sh = sha256(sha256(vh160_p2sh))[:4]
            addr_p2sh = base58.b58encode(vh160_p2sh + checksum_p2sh).decode('utf-8')
            
            if addr_p2sh in target_addresses:
                res = f"\n\n🎉 FOUND! [Nested SegWit] Address: {addr_p2sh} | Private Key (Hex): {priv_bytes.hex()}\n"
                print(res)
                with open(output_file, 'a') as f:
                    f.write(res)
    except:
        pass

# 5. Loop Utama Pencarian Berurutan
print("\n⏱️ Aturan Timer: Berjalan 10 menit, Istirahat (Sleep) 2 menit.")
start_session_time = time.time()
last_sleep_time = time.time()
total_checked = 0
status_info = "⚡ SEQUENTIAL"
batch_size = 5000 
cpu_cores = os.cpu_count() or 2

try:
    while current_priv_int < END_INT:
        current_time = time.time()
        
        # FITUR SLEEP 10 MENIT (600 Detik) - TANPA MENULIS KE FILE
        if current_time - last_sleep_time >= 600:
            print(f"\n\n💤 [SLEEP] Menjaga stabilitas akun. Istirahat 2 menit...")
            for remaining in range(120, 0, -1):
                sys.stdout.write(f"\r⏰ Aktif kembali dalam: {remaining} detik... \x1b[K")
                sys.stdout.flush()
                time.sleep(1)
            print("\n🚀 [WAKEUP] Melanjutkan pencarian berurutan...\n")
            last_sleep_time = time.time()
            start_session_time += 120 + 600
            
        # Batasi proses agar tidak melewati batas akhir (END_INT) pada batch terakhir
        current_batch = min(batch_size, END_INT - current_priv_int)
        
        with ThreadPoolExecutor(max_workers=cpu_cores) as executor:
            futures = [
                executor.submit(process_single_key, current_priv_int + i, target_addresses, output_file)
                for i in range(current_batch)
            ]
            for future in futures:
                future.result()
                
        total_checked += current_batch
        
        # Kalkulasi Kecepatan
        elapsed = time.time() - start_session_time
        speed = total_checked / elapsed if elapsed > 0 else 0
        
        current_priv_hex = current_priv_int.to_bytes(32, byteorder='big').hex()
        sys.stdout.write(f"\r🔍 [{status_info}] Key: {current_priv_hex[:24]}... | Checked: {total_checked:,} | Speed: {speed:.1f} Keys/s\x1b[K")
        sys.stdout.flush()
        
        current_priv_int += current_batch

    print(f"\n\n🏁 Selesai! Rentang pencarian telah mencapai Batas Akhir Baris 2.")

except KeyboardInterrupt:
    print(f"\n\n🛑 Pencarian dihentikan manual oleh pengguna.")
    sys.exit(0)
