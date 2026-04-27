
import sqlite3
import os
import hashlib
from datetime import datetime

class SQLiteDB:
    """
    SQLite Veritabanı Sınıfı - Çevrimdışı Mod
    SupabaseDB sınıfı ile aynı metodları sağlar.
    """
    
    def __init__(self, db_path="budun.db"):
        self.db_path = db_path
        self._init_db()
        print(f"OK SQLite Veritabanı Bağlandı: {self.db_path}")

    def _get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row  # Dict benzeri erişim için
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _init_db(self):
        conn = self._get_connection()
        cursor = conn.cursor()
        
        # 1. Satışçılar Tablosu
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS satiscilar (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ad_soyad TEXT NOT NULL UNIQUE,
                telefon TEXT,
                email TEXT,
                komisyon_orani REAL DEFAULT 15.00,
                durum TEXT DEFAULT 'Aktif',
                kayit_tarihi DATETIME DEFAULT CURRENT_TIMESTAMP,
                guncelleme_tarihi DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 2. Müşteriler Tablosu
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS musteriler (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ad_soyad TEXT NOT NULL,
                tc_no TEXT UNIQUE,
                telefon TEXT,
                email TEXT,
                adres TEXT,
                kayit_tarihi DATETIME DEFAULT CURRENT_TIMESTAMP,
                guncelleme_tarihi DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 3. Poliçeler Tablosu
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS policeler (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                musteri_id INTEGER NOT NULL REFERENCES musteriler(id) ON DELETE CASCADE,
                satisci_id INTEGER REFERENCES satiscilar(id) ON DELETE SET NULL,
                police_no TEXT UNIQUE NOT NULL,
                sigorta_turu TEXT NOT NULL,
                sirket TEXT NOT NULL,
                baslangic_tarihi DATE NOT NULL,
                bitis_tarihi DATE NOT NULL,
                prim_tutari REAL DEFAULT 0,
                komisyon_tutari REAL DEFAULT 0,
                odenen_tutar REAL DEFAULT 0,
                odeme_tarihi DATETIME,
                odeme_sekli TEXT DEFAULT 'Nakit',
                aciklama TEXT,
                yenileme_durumu TEXT DEFAULT 'Süreç devam ediyor',
                plaka TEXT,
                belge_seri TEXT,
                kayit_tarihi DATETIME DEFAULT CURRENT_TIMESTAMP,
                guncelleme_tarihi DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 4. Finans Kayıtları Tablosu
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS finans_kayitlari (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                police_id INTEGER NOT NULL REFERENCES policeler(id) ON DELETE CASCADE,
                borc_tutari REAL DEFAULT 0,
                odenen_tutar REAL DEFAULT 0,
                kalan_borc REAL DEFAULT 0,
                kayit_tarihi DATETIME DEFAULT CURRENT_TIMESTAMP,
                guncelleme_tarihi DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 5. Kullanıcılar Tablosu
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS kullanicilar (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kullanici_adi TEXT NOT NULL UNIQUE,
                sifre_hash TEXT NOT NULL,
                ad_soyad TEXT NOT NULL,
                durum TEXT DEFAULT 'Aktif',
                kayit_tarihi DATETIME DEFAULT CURRENT_TIMESTAMP,
                guncelleme_tarihi DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # 6. Komisyon Oranları Tablosu
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS komisyon_oranlari (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sigorta_turu TEXT NOT NULL UNIQUE,
                komisyon_orani REAL NOT NULL DEFAULT 15.00,
                kayit_tarihi DATETIME DEFAULT CURRENT_TIMESTAMP,
                guncelleme_tarihi DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Varsayılan Satışçı
        cursor.execute("INSERT OR IGNORE INTO satiscilar (ad_soyad) VALUES ('Genel')")
        
        # Varsayılan Komisyon Oranları
        defaults = [
            ('Kasko', 15.00), ('Trafik', 10.00), ('Konut', 15.00),
            ('İşyeri', 15.00), ('Sağlık', 18.00), ('Hayat', 22.00),
            ('Dask', 10.00), ('Seyahat', 17.00), ('Ferdi Kaza', 16.00)
        ]
        cursor.executemany("INSERT OR IGNORE INTO komisyon_oranlari (sigorta_turu, komisyon_orani) VALUES (?, ?)", defaults)
        
        conn.commit()
        conn.close()

    def _dict_factory(self, cursor, row):
        d = {}
        for idx, col in enumerate(cursor.description):
            d[col[0]] = row[idx]
        return d

    def _query(self, sql, params=(), one=False):
        conn = self._get_connection()
        conn.row_factory = self._dict_factory
        cur = conn.cursor()
        try:
            cur.execute(sql, params)
            if one:
                rv = cur.fetchone()
            else:
                rv = cur.fetchall()
            return rv
        except sqlite3.Error as e:
            print(f"SQL Error: {e}")
            return None if one else []
        finally:
            conn.close()

    def _execute(self, sql, params=()):
        conn = self._get_connection()
        try:
            cur = conn.cursor()
            cur.execute(sql, params)
            conn.commit()
            return True, "Başarılı"
        except sqlite3.Error as e:
            error_msg = str(e)
            if "UNIQUE constraint failed" in error_msg:
                if "police_no" in error_msg:
                    error_msg = "Bu poliçe numarası sistemde zaten kayıtlı! Aynı poliçe numarasını birden fazla kez kullanamazsınız."
                elif "tc_kimlik" in error_msg:
                    error_msg = "Bu TC Kimlik numarasıyla kayıtlı bir müşteri zaten var!"
                elif "kullanici_adi" in error_msg:
                    error_msg = "Bu kullanıcı adı zaten alınmış, lütfen başka bir kullanıcı adı belirleyin!"
                else:
                    error_msg = "Bu kayıt sistemde zaten mevcut! Lütfen bilgileri kontrol edin."
            print(f"SQL execute error: {e}")
            return False, error_msg
        finally:
            conn.close()

    # ==================== POLİÇE İŞLEMLERİ ====================

    def get_policeler(self):
        return self._query("SELECT * FROM policeler ORDER BY kayit_tarihi DESC")

    def police_listesi_getir(self):
        """Poliçe listesini getir (formatlanmış) - JOINS"""
        sql = """
            SELECT 
                m.ad_soyad as musteri_ad,
                p.police_no,
                p.sigorta_turu,
                p.sirket,
                p.baslangic_tarihi,
                p.bitis_tarihi,
                p.prim_tutari,
                p.komisyon_tutari,
                s.ad_soyad as satisci_ad
            FROM policeler p
            LEFT JOIN musteriler m ON p.musteri_id = m.id
            LEFT JOIN satiscilar s ON p.satisci_id = s.id
            ORDER BY p.kayit_tarihi DESC
        """
        rows = self._query(sql)
        # Main.py tuple listesi bekliyor
        result = []
        for r in rows:
            result.append((
                r.get('musteri_ad', 'Bilinmiyor'),
                r.get('police_no'),
                r.get('sigorta_turu'),
                r.get('sirket'),
                r.get('baslangic_tarihi'),
                r.get('bitis_tarihi'),
                r.get('prim_tutari'),
                r.get('komisyon_tutari'),
                r.get('satisci_ad', '-')
            ))
        return result

    def musteri_ekle(self, ad_soyad, tc_no='', telefon='', email='', adres=''):
        sql = """
            INSERT INTO musteriler (ad_soyad, tc_no, telefon, email, adres)
            VALUES (?, ?, ?, ?, ?)
        """
        success, msg = self._execute(sql, (ad_soyad, tc_no, telefon, email, adres))
        if success:
            # Response mock (requests kütüphanesini taklit etmiyoruz ama mantık aynı)
            # SupabaseDB _post, True döndürüyor
            return True, "Başarılı" 
        return False, msg

    def police_ekle(self, musteri_id, police_no, sigorta_turu, sirket, baslangic, bitis, 
                    prim=0, komisyon=0, aciklama='', satisci_id=None, odeme_sekli='Nakit',
                    plaka='', belge_seri='', kutu=''):
        sql = """
            INSERT INTO policeler (musteri_id, police_no, sigorta_turu, sirket, baslangic_tarihi, bitis_tarihi,
                                 prim_tutari, komisyon_tutari, aciklama, satisci_id, odeme_sekli, plaka, belge_seri)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        return self._execute(sql, (musteri_id, police_no, sigorta_turu, sirket, baslangic, bitis,
                                 prim, komisyon, aciklama, satisci_id, odeme_sekli, plaka, belge_seri))

    def musterileri_getir(self):
        return self._query("SELECT * FROM musteriler ORDER BY ad_soyad ASC")

    def satiscilari_getir(self):
        return self._query("SELECT * FROM satiscilar WHERE durum = 'Aktif' ORDER BY ad_soyad ASC")

    def police_detay_getir(self, police_id):
        return self._query("SELECT * FROM policeler WHERE id = ?", (police_id,), one=True)

    def police_no_ile_getir(self, police_no):
        return self._query("SELECT * FROM policeler WHERE police_no = ?", (police_no,), one=True)

    def police_guncelle(self, police_id, police_no, sigorta_turu, sirket, baslangic_tarihi, bitis_tarihi, prim_tutari, komisyon_tutari, aciklama, satisci_id, odeme_sekli, plaka='', belge_seri='', kutu=''):
        sql = """
            UPDATE policeler SET
                police_no = ?, sigorta_turu = ?, sirket = ?, baslangic_tarihi = ?, bitis_tarihi = ?,
                prim_tutari = ?, komisyon_tutari = ?, aciklama = ?, satisci_id = ?, odeme_sekli = ?,
                plaka = ?, belge_seri = ?, guncelleme_tarihi = CURRENT_TIMESTAMP
            WHERE id = ?
        """
        return self._execute(sql, (police_no, sigorta_turu, sirket, baslangic_tarihi, bitis_tarihi, 
                                 prim_tutari, komisyon_tutari, aciklama, satisci_id, odeme_sekli, 
                                 plaka, belge_seri, police_id))

    def police_sil(self, police_id):
        return self._execute("DELETE FROM policeler WHERE id = ?", (police_id,))

    def satisci_ekle(self, ad_soyad, telefon='', email='', komisyon_orani=0):
        sql = "INSERT INTO satiscilar (ad_soyad, telefon, email, komisyon_orani) VALUES (?, ?, ?, ?)"
        return self._execute(sql, (ad_soyad, telefon, email, komisyon_orani))

    def yenileme_durumu_guncelle(self, police_id, yenileme_durumu):
        sql = "UPDATE policeler SET yenileme_durumu = ? WHERE id = ?"
        return self._execute(sql, (yenileme_durumu, police_id))

    def nakit_policeleri_getir(self):
        return self._query("SELECT * FROM policeler WHERE odeme_sekli = 'Nakit' ORDER BY kayit_tarihi DESC")

    def finans_kayitlari_getir(self):
        return self._query("SELECT * FROM finans_kayitlari ORDER BY kayit_tarihi DESC")

    def finans_guncelle(self, police_id, yeni_odeme, odeme_tarihi=None):
        conn = self._get_connection()
        conn.row_factory = self._dict_factory
        cur = conn.cursor()
        try:
            # Mevcut durumu al
            cur.execute("SELECT odenen_tutar FROM policeler WHERE id = ?", (police_id,))
            row = cur.fetchone()
            if not row:
                return False, "Poliçe bulunamadı"
            
            mevcut_odenen = row['odenen_tutar'] or 0
            yeni_toplam = mevcut_odenen + yeni_odeme
            
            if not odeme_tarihi:
                odeme_tarihi = datetime.now().isoformat()
            
            # Güncelle
            cur.execute("""
                UPDATE policeler SET odenen_tutar = ?, odeme_tarihi = ? WHERE id = ?
            """, (yeni_toplam, odeme_tarihi, police_id))
            
            conn.commit()
            return True, f"Ödeme kaydedildi! Toplam ödenen: {yeni_toplam:,.2f} TL"
        except sqlite3.Error as e:
            return False, str(e)
        finally:
            conn.close()

    def finans_detay_getir(self, police_id):
        sql = """
            SELECT 
                p.police_no,
                m.ad_soyad as musteri_adi,
                p.sigorta_turu,
                p.sirket,
                p.prim_tutari,
                p.odenen_tutar
            FROM policeler p
            LEFT JOIN musteriler m ON p.musteri_id = m.id
            WHERE p.id = ?
        """
        row = self._query(sql, (police_id,), one=True)
        if not row:
            return None
            
        prim = row['prim_tutari']
        borc = prim
        odenen = row['odenen_tutar'] or 0
        kalan = borc - odenen
        
        return (
            row['police_no'],
            row['musteri_adi'],
            row['sigorta_turu'],
            row['sirket'],
            prim,
            borc, 
            odenen,
            kalan
        )

    def capraz_satis_policeleri_getir(self, musteri_id=None):
        if musteri_id:
            return self._query("SELECT * FROM policeler WHERE musteri_id = ?", (musteri_id,))
        else:
            return self._query("SELECT * FROM policeler ORDER BY kayit_tarihi DESC")

    def capraz_satis_onerileri_getir(self, sigorta_turu):
         oneriler = {
            "Trafik": ["Kasko", "Ferdi Kaza"],
            "Kasko": ["Trafik", "Ferdi Kaza", "Seyahat"],
            "Konut": ["Dask", "Ferdi Kaza", "Hayat"],
            "İşyeri": ["Dask", "Ferdi Kaza", "Hayat", "Sağlık"],
            "Sağlık": ["Hayat", "Ferdi Kaza"],
            "Hayat": ["Sağlık", "Ferdi Kaza"],
            "Seyahat": ["Kasko", "Sağlık"],
            "Dask": ["Konut", "Deprem"],
        }
         return oneriler.get(sigorta_turu, [])

    def yenileme_policeleri_getir(self, baslangic_tarih, bitis_tarih):
        # NOT: Tarih karşılaştırması SQLite'ta string olarak yapılır (YYYY-MM-DD)
        # Gelen format kontrol edilmeli ama genelde YYYY-MM-DD gelir
        sql = """
            SELECT * FROM policeler 
            WHERE bitis_tarihi BETWEEN ? AND ?
            ORDER BY bitis_tarihi ASC
        """
        return self._query(sql, (baslangic_tarih, bitis_tarih))

    def musteri_police_detay_getir(self, musteri_id):
        return self._query("SELECT * FROM policeler WHERE musteri_id = ? ORDER BY kayit_tarihi DESC", (musteri_id,))

    def close(self):
        pass

    # ==================== KULLANICI YÖNETİMİ ====================
    
    def _hash_sifre(self, sifre):
        return hashlib.sha256(sifre.encode('utf-8')).hexdigest()

    def kullanici_ekle(self, kullanici_adi, sifre, ad_soyad, durum='Aktif'):
        sifre_hash = self._hash_sifre(sifre)
        sql = "INSERT INTO kullanicilar (kullanici_adi, sifre_hash, ad_soyad, durum) VALUES (?, ?, ?, ?)"
        return self._execute(sql, (kullanici_adi, sifre_hash, ad_soyad, durum))

    def kullanicilari_getir(self, durum=None):
        if durum:
            return self._query("SELECT * FROM kullanicilar WHERE durum = ? ORDER BY ad_soyad ASC", (durum,))
        else:
            return self._query("SELECT * FROM kullanicilar ORDER BY ad_soyad ASC")

    def kullanici_guncelle(self, kullanici_id, kullanici_adi=None, sifre=None, ad_soyad=None, durum=None):
        conn = self._get_connection()
        try:
            cur = conn.cursor()
            updates = []
            params = []
            
            if kullanici_adi:
                updates.append("kullanici_adi = ?")
                params.append(kullanici_adi)
            if sifre:
                updates.append("sifre_hash = ?")
                params.append(self._hash_sifre(sifre))
            if ad_soyad:
                updates.append("ad_soyad = ?")
                params.append(ad_soyad)
            if durum:
                updates.append("durum = ?")
                params.append(durum)
                
            if not updates:
                return False, "Güncellenecek alan yok"
            
            updates.append("guncelleme_tarihi = CURRENT_TIMESTAMP")
            
            sql = f"UPDATE kullanicilar SET {', '.join(updates)} WHERE id = ?"
            params.append(kullanici_id)
            
            cur.execute(sql, params)
            conn.commit()
            return True, "Kullanıcı güncellendi"
        except sqlite3.Error as e:
            return False, str(e)
        finally:
            conn.close()

    def kullanici_sil(self, kullanici_id):
        return self._execute("DELETE FROM kullanicilar WHERE id = ?", (kullanici_id,))

    def kullanici_giris_kontrol(self, kullanici_adi, sifre):
        user = self._query("SELECT * FROM kullanicilar WHERE kullanici_adi = ?", (kullanici_adi,), one=True)
        
        if not user:
            return False, None
            
        if user['durum'] != 'Aktif':
            return False, None
            
        if user['sifre_hash'] == self._hash_sifre(sifre):
            kullanici_bilgisi = {
                'id': user['id'],
                'kullanici_adi': user['kullanici_adi'],
                'ad_soyad': user['ad_soyad'],
                'durum': user['durum']
            }
            return True, kullanici_bilgisi
        
        return False, None

    def kullanici_adi_mevcut_mu(self, kullanici_adi, kullanici_id=None):
        sql = "SELECT id FROM kullanicilar WHERE kullanici_adi = ?"
        params = [kullanici_adi]
        if kullanici_id:
            sql += " AND id != ?"
            params.append(kullanici_id)
            
        user = self._query(sql, tuple(params), one=True)
        return user is not None

    # ==================== KOMİSYON ORANLARI ====================
    
    def komisyon_oranlari_getir(self):
        return self._query("SELECT * FROM komisyon_oranlari ORDER BY sigorta_turu ASC")

    def komisyon_orani_getir(self, sigorta_turu):
        row = self._query("SELECT komisyon_orani FROM komisyon_oranlari WHERE sigorta_turu = ?", (sigorta_turu,), one=True)
        if row:
            return row['komisyon_orani'] / 100.0
        return 0.15

    def komisyon_orani_guncelle(self, sigorta_turu, komisyon_orani):
        sql = "UPDATE komisyon_oranlari SET komisyon_orani = ?, guncelleme_tarihi = CURRENT_TIMESTAMP WHERE sigorta_turu = ?"
        return self._execute(sql, (komisyon_orani, sigorta_turu))
    
    def komisyon_orani_ekle(self, sigorta_turu, komisyon_orani):
        sql = "INSERT INTO komisyon_oranlari (sigorta_turu, komisyon_orani) VALUES (?, ?)"
        return self._execute(sql, (sigorta_turu, komisyon_orani))
