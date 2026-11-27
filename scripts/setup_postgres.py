"""Download portable PostgreSQL (v16), initialize data cluster, and start server."""
import os
import subprocess
import sys
import time
import zipfile
import httpx

PG_DIR = r"C:\Users\ADMIN\pgsql"
BIN_DIR = os.path.join(PG_DIR, "bin")
DATA_DIR = os.path.join(PG_DIR, "data")
LOG_FILE = os.path.join(PG_DIR, "server.log")
ZIP_URL = "https://get.enterprisedb.com/postgresql/postgresql-16.2-1-windows-x64-binaries.zip"
ZIP_PATH = r"C:\Users\ADMIN\pgsql.zip"

def download_and_extract():
    if not os.path.exists(os.path.join(BIN_DIR, "postgres.exe")):
        print(f"Downloading PostgreSQL binaries from {ZIP_URL}...")
        with httpx.stream("GET", ZIP_URL, follow_redirects=True, timeout=600.0) as resp:
            resp.raise_for_status()
            total = int(resp.headers.get("content-length", 0))
            downloaded = 0
            with open(ZIP_PATH, "wb") as f:
                for chunk in resp.iter_bytes(chunk_size=4 * 1024 * 1024):
                    f.write(chunk)
                    downloaded += len(chunk)
                    if total:
                        print(f"Downloaded {downloaded // (1024*1024)}MB / {total // (1024*1024)}MB", end="\r")
        print("\nExtracting PostgreSQL to C:\\Users\\ADMIN ...")
        with zipfile.ZipFile(ZIP_PATH, "r") as z:
            z.extractall(r"C:\Users\ADMIN")
        if os.path.exists(ZIP_PATH):
            os.remove(ZIP_PATH)
        print("Extraction complete.")

def init_and_start():
    initdb = os.path.join(BIN_DIR, "initdb.exe")
    pg_ctl = os.path.join(BIN_DIR, "pg_ctl.exe")
    
    if not os.path.exists(os.path.join(DATA_DIR, "PG_VERSION")):
        print(f"Initializing database cluster at {DATA_DIR}...")
        os.makedirs(DATA_DIR, exist_ok=True)
        res = subprocess.run([initdb, "-D", DATA_DIR, "-U", "postgres", "-A", "trust", "--encoding=UTF8"], capture_output=True, text=True)
        print("initdb output:", res.stdout, res.stderr)
        if res.returncode != 0:
            raise RuntimeError(f"initdb failed with code {res.returncode}")

    print("Checking if postgres server is running...")
    status = subprocess.run([pg_ctl, "-D", DATA_DIR, "status"], capture_output=True, text=True)
    if "is running" not in status.stdout:
        print("Starting postgres server...")
        res = subprocess.run([pg_ctl, "-D", DATA_DIR, "-l", LOG_FILE, "-o", "-p 5432", "start"], capture_output=True, text=True)
        print("pg_ctl start output:", res.stdout, res.stderr)
        time.sleep(3)
    else:
        print("Postgres is already running.")

if __name__ == "__main__":
    download_and_extract()
    init_and_start()
    print("PostgreSQL setup completed successfully.")
