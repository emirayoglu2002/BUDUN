import os
import threading
from datetime import datetime
from supabase import create_client, Client

SUPABASE_URL = 'https://kyxatinrodudblqzufaa.supabase.co'
SUPABASE_KEY = 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6Imt5eGF0aW5yb2R1ZGJscXp1ZmFhIiwicm9sZSI6InNlcnZpY2Vfcm9sZSIsImlhdCI6MTc3NzI4ODQ0MiwiZXhwIjoyMDkyODY0NDQyfQ.UtvxLSYWHwUXDLqDkvYlXw1cEh-fDD3SHb1ziZR4J8U'

def yedekle_arka_plan():
    """Arka planda yedekleme yapar"""
    try:
        supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
        
        # Bucket'ın var olduğundan emin ol
        try:
            supabase.storage.get_bucket('backups')
        except Exception:
            try:
                supabase.storage.create_bucket('backups')
            except Exception:
                pass
                
        # Dosya yolu ve zaman damgalı isim
        dosya_yolu = 'budun.db'
        if not os.path.exists(dosya_yolu):
            return
            
        zaman = datetime.now().strftime("%Y%m%d_%H%M%S")
        hedef_isim = f"budun_yedek_{zaman}.db"
        
        # Ana yedek (her zaman en günceli yansıtır)
        with open(dosya_yolu, 'rb') as f:
            supabase.storage.from_('backups').upload('budun_guncel.db', f, {'upsert': 'true'})
            
        # Zaman damgalı yedek (geçmişe dönük kopyalar)
        with open(dosya_yolu, 'rb') as f:
            supabase.storage.from_('backups').upload(hedef_isim, f, {'upsert': 'true'})
            
        print("[BULUT] Supabase yedekleme başarılı!")
    except Exception as e:
        print(f"[BULUT HATA] Yedekleme başarısız: {e}")

def baslat():
    """Yedeklemeyi ayrı bir thread'de başlatır"""
    print("[BULUT] Supabase yedekleme başlatılıyor...")
    t = threading.Thread(target=yedekle_arka_plan)
    t.start()
    return t
