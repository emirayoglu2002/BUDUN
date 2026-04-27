import sys
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, 
                               QComboBox, QTextEdit, QDateEdit, QMessageBox,
                               QGroupBox, QFormLayout, QTabWidget, QSplitter,
                               QTableWidget, QTableWidgetItem, QHeaderView, QScrollArea,
                               QDialog, QCheckBox)
from PySide6.QtCore import QDate, Qt, QTimer, QPropertyAnimation, QEasingCurve, QRect, QMargins
from PySide6.QtGui import QFont, QIcon, QColor, QCursor, QPainter, QPen
from PySide6.QtCharts import QChart, QChartView, QPieSeries, QBarSeries, QBarSet, QBarCategoryAxis, QValueAxis

# Yalnızca yerel SQLite veritabanı (Supabase bağlantısı koparıldı)
from database_sqlite import SQLiteDB as Database

from datetime import datetime

# Global database instance cache (performans için)
_global_db_instance = None

def get_komisyon_orani(sigorta_turu, db=None):
    """Sigorta türüne göre komisyon oranını döndürür (Trafik/Dask %10, Diğerleri %15)"""
    tur = sigorta_turu.lower() if sigorta_turu else ""
    if "trafik" in tur or "dask" in tur:
        return 0.10
    return 0.15


class SigortaAcenteApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.db = Database()
        
        # PERFORMANS İYİLEŞTİRMESİ: Cache sistemi
        self._musteriler_cache = None
        self._satiscilar_cache = None
        self._cache_time = None
        self._cache_timeout = 300  # 5 dakika cache süresi (saniye)
        
        # Otomatik yenileme ayarları
        self.auto_refresh_enabled = True  # Başlangıçta açık
        self.refresh_interval = 30000  # 30 saniye (milisaniye cinsinden)
        
        # PERFORMANS İYİLEŞTİRMESİ: Arama debouncing timer'ları
        self.arama_timer = QTimer()
        self.arama_timer.setSingleShot(True)
        self.arama_timer.setInterval(300) # 300ms bekle
        self.arama_timer.timeout.connect(self.police_filtrele)
        
        self.yenileme_arama_timer = QTimer()
        self.yenileme_arama_timer.setSingleShot(True)
        self.yenileme_arama_timer.setInterval(300)
        self.yenileme_arama_timer.timeout.connect(self.yenileme_filtrele)
        
        self.init_ui()
        self.setup_auto_refresh()  # Otomatik yenilemeyi başlat
        
        # İlk yükleme - cache'i doldur
        self.refresh_cache()
    
    def init_ui(self):
        """Ana pencereyi oluştur"""
        self.setWindowTitle("BUDUN - Sigorta Yönetim Sistemi")
        self.setGeometry(100, 100, 900, 700)
        
        # Ana widget ve layout
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        main_layout = QVBoxLayout()
        main_widget.setLayout(main_layout)
        
        # Üst Bölüm - Ayarlar butonu (Artık BUDUN yazıyor) sol üstte
        ust_layout = QHBoxLayout()
        
        # SOL ÜST - Ayarlar Butonu (BUDUN Logosu Görünümlü)
        ayarlar_btn = QPushButton("BUDUN")
        ayarlar_btn.setObjectName("budunSettingsBtn")
        ayarlar_btn.clicked.connect(self.open_ayarlar_dialog)
        ust_layout.addWidget(ayarlar_btn, alignment=Qt.AlignLeft | Qt.AlignTop)
        
        # Boşluk (Sağa doğru genişler)
        ust_layout.addStretch()
        
        main_layout.addLayout(ust_layout)
        
        # Tab Widget
        self.tab_widget = QTabWidget()
        main_layout.addWidget(self.tab_widget)
        
        # Dashboard (Ana Sayfa) Sekmesi
        dashboard_tab = QWidget()
        self.tab_widget.addTab(dashboard_tab, "📊 ANA SAYFA")
        self.setup_dashboard_tab(dashboard_tab)
        
        # Müşteri ve Poliçe Ekleme Sekmesi
        musteri_police_tab = QWidget()
        self.tab_widget.addTab(musteri_police_tab, "POLİÇE GİRİŞ")
        
        self.setup_musteri_police_tab(musteri_police_tab)
        
        # Yenilemeler Sekmesi
        yenilemeler_tab = QWidget()
        self.tab_widget.addTab(yenilemeler_tab, "YENİLEMELER")
        
        self.setup_yenilemeler_tab(yenilemeler_tab)
        
        # Raporlar Sekmesi
        raporlar_tab = QWidget()
        self.tab_widget.addTab(raporlar_tab, "RAPORLAR")
        
        self.setup_raporlar_tab(raporlar_tab)
        
        # Finans Sekmesi
        finans_tab = QWidget()
        self.tab_widget.addTab(finans_tab, "FİNANS")
        
        self.setup_finans_tab(finans_tab)
        
        # Sekme değiştiğinde tetiklenecek olay
        self.tab_widget.currentChanged.connect(self.on_tab_changed)
        
        # Stil ayarları - GRİ MAVİ TEMA
        self.setAccessibleDescription("""
            QMainWindow {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #bbdefb, stop:1 #cfd8dc);
            }
            QGroupBox {
                font-weight: bold;
                border: 2px solid #78909c;
                border-radius: 8px;
                margin-top: 10px;
                padding-top: 15px;
                background-color: #ffffff;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
                color: #37474f;
            }
            QLineEdit, QComboBox, QDateEdit, QTextEdit {
                padding: 8px;
                border: 2px solid #90a4ae;
                border-radius: 4px;
                background-color: #fafafa;
                font-size: 11pt;
                color: #263238;
            }
            QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QTextEdit:focus {
                border: 2px solid #1976d2;
                background-color: #ffffff;
            }
            QPushButton {
                padding: 10px 20px;
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #1976d2, stop:1 #1565c0);
                color: white;
                border: none;
                border-radius: 5px;
                font-size: 11pt;
                font-weight: bold;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #1565c0, stop:1 #0d47a1);
            }
            QPushButton:pressed {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #0d47a1, stop:1 #0d47a1);
            }
            QLabel {
                font-size: 10pt;
                color: #37474f;
            }
            QTabWidget::pane {
                border: 2px solid #78909c;
                border-radius: 5px;
                background-color: #ffffff;
            }
            QTabBar::tab {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #b0bec5, stop:1 #90a4ae);
                color: #263238;
                padding: 10px 20px;
                border-top-left-radius: 5px;
                border-top-right-radius: 5px;
                margin-right: 2px;
            }
            QTabBar::tab:selected {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #1976d2, stop:1 #1565c0);
                color: white;
            }
        """)
    
    def on_tab_changed(self, index):
        """Sekme değiştiğinde çalışır"""
        if index == 0: # Ana Sayfa sekmesi
            self.update_dashboard_stats()
            
    def setup_dashboard_tab(self, tab):
        """Ana sayfa özet ekranını oluşturur"""
        layout = QVBoxLayout()
        tab.setLayout(layout)
        
        # Karşılama
        self.hosgeldin_label = QLabel("Hoş Geldiniz, <b>Admin</b>")
        self.hosgeldin_label.setStyleSheet("font-size: 16pt; color: #1e3a8a; margin-top: 10px; margin-bottom: 20px;")
        layout.addWidget(self.hosgeldin_label)
        
        # Kartlar Container
        cards_layout = QHBoxLayout()
        
        # Kart oluşturma fonksiyonu
        def create_card(title, color):
            card = QWidget()
            card.setStyleSheet(f"""
                QWidget {{
                    background-color: {color};
                    border-radius: 10px;
                }}
            """)
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(15, 20, 15, 20)
            
            title_label = QLabel(title)
            title_label.setStyleSheet("color: rgba(255, 255, 255, 0.85); font-weight: bold; font-size: 11pt; background: transparent; border: none;")
            title_label.setAlignment(Qt.AlignCenter)
            card_layout.addWidget(title_label)
            
            value_label = QLabel("0")
            value_label.setStyleSheet("color: white; font-weight: bold; font-size: 26pt; background: transparent; border: none;")
            value_label.setAlignment(Qt.AlignCenter)
            card_layout.addWidget(value_label)
            
            return card, value_label
            
        # Kartları Ekle
        self.card_musteri_widget, self.lbl_toplam_musteri = create_card("👥 Toplam Müşteri", "#0f172a") # Koyu Lacivert (Slate 900)
        self.card_police_widget, self.lbl_toplam_police = create_card("📄 Toplam Poliçe", "#1e3a8a") # Gece Mavisi (Blue 900)
        self.card_yaklasan_widget, self.lbl_yaklasan_police = create_card("⏳ Yaklaşan Yenileme", "#e11d48") # Kırmızı (Rose 600)
        self.card_komisyon_widget, self.lbl_aylik_komisyon = create_card("💰 Bu Ayki Komisyon", "#0284c7") # Canlı Mavi (Sky 600)
        
        cards_layout.addWidget(self.card_musteri_widget)
        cards_layout.addWidget(self.card_police_widget)
        cards_layout.addWidget(self.card_yaklasan_widget)
        cards_layout.addWidget(self.card_komisyon_widget)
        
        layout.addLayout(cards_layout)
        
        # --- GRAFİKLER ---
        charts_layout = QHBoxLayout()
        
        # 1. Pasta Grafik (Branş Dağılımı)
        self.pie_series = QPieSeries()
        self.pie_chart = QChart()
        self.pie_chart.addSeries(self.pie_series)
        self.pie_chart.setTitle("Poliçe Branş Dağılımı")
        self.pie_chart.setAnimationOptions(QChart.AnimationOption.SeriesAnimations)
        self.pie_chart.setBackgroundVisible(False)
        self.pie_chart.legend().setAlignment(Qt.AlignRight)
        
        self.pie_view = QChartView(self.pie_chart)
        self.pie_view.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.pie_view.setStyleSheet("background: transparent;")
        
        # 2. Bar Grafik (Son 6 Ay Kazanç)
        self.bar_series = QBarSeries()
        self.bar_chart = QChart()
        self.bar_chart.addSeries(self.bar_series)
        self.bar_chart.setTitle("Aylık Komisyon Geliri (₺)")
        self.bar_chart.setAnimationOptions(QChart.AnimationOption.SeriesAnimations)
        self.bar_chart.setBackgroundVisible(False)
        self.bar_chart.legend().setVisible(False)
        
        self.axis_x = QBarCategoryAxis()
        self.bar_chart.addAxis(self.axis_x, Qt.AlignBottom)
        self.bar_series.attachAxis(self.axis_x)
        
        self.axis_y = QValueAxis()
        self.axis_y.setLabelFormat("%.0f")
        self.bar_chart.addAxis(self.axis_y, Qt.AlignLeft)
        self.bar_series.attachAxis(self.axis_y)
        
        self.bar_view = QChartView(self.bar_chart)
        self.bar_view.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.bar_view.setStyleSheet("background: transparent;")
        
        # Grafikleri GroupBox içine al
        pie_group = QGroupBox("Satış Dağılımı")
        pie_group.setStyleSheet("QGroupBox { background: #ffffff; border: 1px solid #e2e8f0; border-radius: 12px; margin-top: 15px; } QGroupBox::title { subcontrol-origin: margin; left: 15px; padding: 0 5px; color: #475569; }")
        pie_layout = QVBoxLayout(pie_group)
        pie_layout.addWidget(self.pie_view)
        
        bar_group = QGroupBox("Aylık Performans (Son 6 Ay)")
        bar_group.setStyleSheet("QGroupBox { background: #ffffff; border: 1px solid #e2e8f0; border-radius: 12px; margin-top: 15px; } QGroupBox::title { subcontrol-origin: margin; left: 15px; padding: 0 5px; color: #475569; }")
        bar_layout = QVBoxLayout(bar_group)
        bar_layout.addWidget(self.bar_view)
        
        charts_layout.addWidget(pie_group, 1)
        charts_layout.addWidget(bar_group, 2)
        
        layout.addLayout(charts_layout)
        
        # İlk yükleme
        self.update_dashboard_stats()

    def update_dashboard_stats(self):
        """Dashboard üzerindeki rakamları günceller"""
        try:
            if hasattr(self, 'current_user') and self.current_user:
                self.hosgeldin_label.setText(f"Hoş Geldiniz, <b>{self.current_user.get('ad_soyad', 'Kullanıcı')}</b>")
                
            musteriler = self.db.musterileri_getir()
            policeler = self.db.get_policeler()
            
            self.lbl_toplam_musteri.setText(str(len(musteriler) if musteriler else 0))
            self.lbl_toplam_police.setText(str(len(policeler) if policeler else 0))
            
            # Yaklaşan poliçeler (15 gün)
            bugun = QDate.currentDate()
            son_gun = bugun.addDays(15)
            yaklasan_policeler = self.db.yenileme_policeleri_getir(
                bugun.toString("yyyy-MM-dd"), 
                son_gun.toString("yyyy-MM-dd")
            )
            self.lbl_yaklasan_police.setText(str(len(yaklasan_policeler) if yaklasan_policeler else 0))
            
            # Bu ayki komisyon hesabı
            bu_ay = datetime.now().strftime("%Y-%m")
            aylik_komisyon = 0
            if policeler:
                for p in policeler:
                    tarih = p.get('baslangic_tarihi', '')
                    if tarih.startswith(bu_ay):
                        aylik_komisyon += float(p.get('komisyon_tutari') or 0)
            
            self.lbl_aylik_komisyon.setText(f"{aylik_komisyon:,.0f} ₺")
            
            # --- GRAFİKLERİ GÜNCELLE ---
            
            # 1. Pasta Grafiği
            self.pie_series.clear()
            branslar = {}
            if policeler:
                for p in policeler:
                    tur = p.get('sigorta_turu', 'Diğer')
                    branslar[tur] = branslar.get(tur, 0) + 1
            
            # Pastaya ekle
            renkler = ["#0284c7", "#38bdf8", "#818cf8", "#4f46e5", "#0ea5e9", "#bae6fd"]
            renk_idx = 0
            for tur, miktar in branslar.items():
                slice = self.pie_series.append(tur, miktar)
                slice.setLabelVisible(True)
                slice.setColor(QColor(renkler[renk_idx % len(renkler)]))
                slice.setBorderColor(QColor("white"))
                slice.setBorderWidth(2)
                renk_idx += 1
                
            # 2. Bar Grafiği (Son 6 Ay)
            self.bar_series.clear()
            aylik_gelirler = {}
            aylar_isim = []
            
            TR_AYLAR = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]
            
            for i in range(5, -1, -1):
                d = bugun.addMonths(-i)
                ay_str = d.toString("yyyy-MM")
                ay_isim_tr = f"{TR_AYLAR[d.month() - 1]} '{d.year() % 100}"
                aylar_isim.append(ay_isim_tr)
                aylik_gelirler[ay_str] = 0.0
                
            if policeler:
                for p in policeler:
                    tarih = p.get('baslangic_tarihi', '')
                    if len(tarih) >= 7:
                        ay_str = tarih[:7]
                        if ay_str in aylik_gelirler:
                            aylik_gelirler[ay_str] += float(p.get('komisyon_tutari') or 0)
            
            bar_set = QBarSet("Komisyon")
            max_val = 0
            for ay_str in aylik_gelirler.keys():
                val = aylik_gelirler[ay_str]
                bar_set.append(val)
                if val > max_val:
                    max_val = val
                    
            bar_set.setColor(QColor("#0284c7"))
            self.bar_series.append(bar_set)
            
            # Eksenleri güncelle
            self.axis_x.clear()
            self.axis_x.append(aylar_isim)
            
            if max_val > 0:
                self.axis_y.setRange(0, max_val * 1.2) # %20 boşluk payı
            else:
                self.axis_y.setRange(0, 1000)
                
        except Exception as e:
            print(f"Dashboard güncellenirken hata oluştu: {e}")
            
    def setup_musteri_police_tab(self, tab):
        """Müşteri ve Poliçe ekleme sekmesini oluştur"""
        # Ana layout
        main_layout = QHBoxLayout()
        tab.setLayout(main_layout)
        
        # Splitter ile sol ve sağ bölüm
        splitter = QSplitter(Qt.Horizontal)
        main_layout.addWidget(splitter)
        
        # SOL TARAF - FORM
        sol_widget = QWidget()
        sol_widget.setAccessibleDescription("""
            QWidget {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                          stop:0 #37474f, stop:1 #263238);
            }
            QLineEdit, QTextEdit {
                background-color: #eceff1;
                color: #000000;
                border: 2px solid #90a4ae;
                border-radius: 4px;
                padding: 5px;
                font-size: 10pt;
            }
            QLineEdit:focus, QTextEdit:focus {
                border: 2px solid #42a5f5;
                background-color: #ffffff;
            }
            QComboBox {
                background-color: #eceff1;
                color: #000000;
                border: 2px solid #90a4ae;
                border-radius: 4px;
                padding: 5px;
                font-size: 10pt;
            }
            QComboBox:focus {
                border: 2px solid #42a5f5;
                background-color: #ffffff;
            }
            QComboBox::drop-down {
                border: none;
                background-color: #b0bec5;
                width: 30px;
                border-top-right-radius: 4px;
                border-bottom-right-radius: 4px;
            }
            QComboBox::down-arrow {
                image: none;
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 6px solid #263238;
                width: 0;
                height: 0;
            }
            QDateEdit {
                background-color: #eceff1;
                color: #000000;
                border: 2px solid #90a4ae;
                border-radius: 4px;
                padding: 5px;
                font-size: 10pt;
            }
            QDateEdit:focus {
                border: 2px solid #42a5f5;
                background-color: #ffffff;
            }
            QDateEdit::drop-down {
                border: none;
                background-color: #b0bec5;
                width: 30px;
                border-top-right-radius: 4px;
                border-bottom-right-radius: 4px;
            }
            QDateEdit::down-arrow {
                image: none;
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 6px solid #263238;
                width: 0;
                height: 0;
            }
        """)
        layout = QVBoxLayout()
        sol_widget.setLayout(layout)
        
        # Sol tarafı doğrudan splitter'a ekle (Scroll Area iptal edildi, tam sığacak)
        splitter.addWidget(sol_widget)
        
        # MÜŞTER BİLGİLERİ BÖLÜMÜ
        musteri_group = QGroupBox("Müşteri Bilgileri")
        musteri_group.setAccessibleDescription("""
            QGroupBox {
                font-weight: bold;
                font-size: 11pt;
                color: white;
                border: 2px solid #546e7a;
                border-radius: 8px;
                margin-top: 12px;
                padding-top: 15px;
                background-color: rgba(69, 90, 100, 0.3);
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                subcontrol-position: top left;
                padding: 5px 10px;
                background-color: #546e7a;
                border-radius: 5px;
                color: white;
            }
        """)
        musteri_layout = QFormLayout()
        musteri_group.setLayout(musteri_layout)
        
        # Form label'larını beyaz yap
        musteri_layout.setLabelAlignment(Qt.AlignRight)
        
        # Müşteri form alanları
        self.ad_soyad_input = QLineEdit()
        ad_label = QLabel("Ad Soyad:")
        ad_label.setAccessibleDescription("color: white;")
        musteri_layout.addRow(ad_label, self.ad_soyad_input)
        
        self.tc_no_input = QLineEdit()
        self.tc_no_input.setMaxLength(11)
        tc_label = QLabel("TC No:")
        tc_label.setAccessibleDescription("color: white;")
        musteri_layout.addRow(tc_label, self.tc_no_input)
        
        self.telefon_input = QLineEdit()
        tel_label = QLabel("Telefon:")
        tel_label.setAccessibleDescription("color: white;")
        musteri_layout.addRow(tel_label, self.telefon_input)
        
        self.email_input = QLineEdit()
        email_label = QLabel("E-mail:")
        email_label.setAccessibleDescription("color: white;")
        musteri_layout.addRow(email_label, self.email_input)
        
        layout.addWidget(musteri_group)
        
        # POLİÇE BİLGİLERİ BÖLÜMÜ
        police_group = QGroupBox("Poliçe Bilgileri")
        police_group.setAccessibleDescription("""
            QGroupBox {
                font-weight: bold;
                font-size: 11pt;
                color: white;
                border: 2px solid #546e7a;
                border-radius: 8px;
                margin-top: 12px;
                padding-top: 15px;
                background-color: rgba(69, 90, 100, 0.3);
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                subcontrol-position: top left;
                padding: 5px 10px;
                background-color: #546e7a;
                border-radius: 5px;
                color: white;
            }
        """)
        police_layout = QFormLayout()
        police_group.setLayout(police_layout)
        
        # Form label'larını beyaz yap
        police_layout.setLabelAlignment(Qt.AlignRight)
        
        # Poliçe form alanları
        self.police_no_input = QLineEdit()
        police_no_label = QLabel("Poliçe No:")
        police_no_label.setAccessibleDescription("color: white;")
        police_layout.addRow(police_no_label, self.police_no_input)
        
        self.sigorta_turu_combo = QComboBox()
        self.sigorta_turu_combo.addItems([
            "Seçiniz",
            "Kasko",
            "Trafik",
            "YeşilKart",
            "İMM",
            "Konut",
            "İşyeri",
            "Dask",
            "TSS",
            "ÖSS",
            "Hayat",
            "YTS",
            "FFL",
            "CMR",
            "Mesleki Sorumluluk",
            "Nakliyat"
        ])
        tur_label = QLabel("Poliçe Türü:")
        tur_label.setAccessibleDescription("color: white;")
        police_layout.addRow(tur_label, self.sigorta_turu_combo)
        
        self.sirket_combo = QComboBox()
        self.sirket_combo.addItems([
            "Seçiniz",
            "Aksigorta",
            "Allianz Sigorta",
            "Anadolu Sigorta",
            "AXA Sigorta",
            "Corpus Sigorta",
            "HDI Sigorta",
            "Mapfre Sigorta",
            "Neova Sigorta",
            "Quick Sigorta",
            "Ray Sigorta",
            "Türk Nippon Sigorta",
            "Türkiye Sigorta",
            "Unico Sigorta"
        ])
        sirket_label = QLabel("Sigorta Şirketi:")
        sirket_label.setAccessibleDescription("color: white;")
        police_layout.addRow(sirket_label, self.sirket_combo)
        
        # Plaka, Belge Seri alanları (Şirket'ten sonra, Tarih'ten önce)
        self.plaka_input = QLineEdit()
        plaka_label = QLabel("Plaka:")
        plaka_label.setAccessibleDescription("color: white;")
        police_layout.addRow(plaka_label, self.plaka_input)
        
        self.belge_seri_input = QLineEdit()
        belge_seri_label = QLabel("Belge Seri:")
        belge_seri_label.setAccessibleDescription("color: white;")
        police_layout.addRow(belge_seri_label, self.belge_seri_input)
        
        self.baslangic_tarihi = QDateEdit()
        self.baslangic_tarihi.setCalendarPopup(True)
        self.baslangic_tarihi.setDate(QDate.currentDate())
        self.baslangic_tarihi.setDisplayFormat("dd.MM.yyyy")
        self.baslangic_tarihi.dateChanged.connect(self.baslangic_tarihi_degisti)
        baslangic_label = QLabel("Başlangıç Tarihi:")
        baslangic_label.setAccessibleDescription("color: white;")
        police_layout.addRow(baslangic_label, self.baslangic_tarihi)
        
        self.bitis_tarihi = QDateEdit()
        self.bitis_tarihi.setCalendarPopup(True)
        self.bitis_tarihi.setDate(QDate.currentDate().addYears(1))
        self.bitis_tarihi.setDisplayFormat("dd.MM.yyyy")
        bitis_label = QLabel("Bitiş Tarihi:")
        bitis_label.setAccessibleDescription("color: white;")
        police_layout.addRow(bitis_label, self.bitis_tarihi)
        
        self.prim_tutari_input = QLineEdit()
        prim_label = QLabel("Prim Tutarı (₺):")
        prim_label.setAccessibleDescription("color: white;")
        police_layout.addRow(prim_label, self.prim_tutari_input)
        
        # Komisyon gösterimi (otomatik hesaplanacak)
        self.komisyon_goster_label = QLabel("0.00 ₺")
        self.komisyon_goster_label.setAccessibleDescription("""
            font-size: 11pt;
            font-weight: bold;
            color: #ffc107;
            padding: 5px;
            background-color: rgba(33, 33, 33, 0.5);
            border-radius: 3px;
        """)
        komisyon_label = QLabel("Komisyon (₺):")
        komisyon_label.setAccessibleDescription("color: white;")
        police_layout.addRow(komisyon_label, self.komisyon_goster_label)
        
        # Otomatik komisyon hesaplama bağlantıları
        self.prim_tutari_input.textChanged.connect(self.ana_form_komisyon_hesapla)
        self.sigorta_turu_combo.currentTextChanged.connect(self.ana_form_komisyon_hesapla)
        
        self.aciklama_input = QTextEdit()
        self.aciklama_input.setMaximumHeight(80)
        aciklama_label = QLabel("Açıklama:")
        aciklama_label.setAccessibleDescription("color: white;")
        police_layout.addRow(aciklama_label, self.aciklama_input)
        
        # Ödeme şekli
        self.odeme_sekli_combo = QComboBox()
        self.odeme_sekli_combo.addItems(["Nakit", "Müşteri Kartı", "Havale"])
        odeme_label = QLabel("Ödeme Şekli:")
        odeme_label.setAccessibleDescription("color: white;")
        police_layout.addRow(odeme_label, self.odeme_sekli_combo)
        
        # Satışçı seçimi
        self.satisci_combo = QComboBox()
        self.satiscilari_yukle()
        satisci_label = QLabel("Satışçı:")
        satisci_label.setAccessibleDescription("color: white;")
        police_layout.addRow(satisci_label, self.satisci_combo)
        
        layout.addWidget(police_group)
        
        # KAYDET BUTONU
        kaydet_btn = QPushButton("💾 KAYDET")
        kaydet_btn.clicked.connect(self.kaydet)
        kaydet_btn.setMinimumHeight(50)
        kaydet_btn.setAccessibleDescription("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #546e7a, stop:1 #37474f);
                font-size: 13pt;
                color: white;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #455a64, stop:1 #263238);
            }
            QPushButton:pressed {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #263238, stop:1 #1a1a1a);
            }
        """)
        layout.addWidget(kaydet_btn)
        
        # Alt taraftaki logo kaldırıldı (Alan form için tam sığacak)
        layout.addStretch()
        
        # SAĞ TARAF - POLİÇE LİSTESİ
        sag_widget = QWidget()
        sag_layout = QVBoxLayout()
        sag_widget.setLayout(sag_layout)
        
        # Liste başlığı
        liste_baslik = QLabel("📋 Kayıtlı Poliçeler")
        liste_baslik.setAccessibleDescription("""
            font-size: 14pt;
            font-weight: bold;
            color: #37474f;
            padding: 10px;
            background-color: #eceff1;
            border-radius: 5px;
        """)
        sag_layout.addWidget(liste_baslik)
        
        # FİLTRE BÖLÜMÜ
        filtre_widget = QWidget()
        filtre_layout = QHBoxLayout()
        filtre_widget.setLayout(filtre_layout)
        
        # Arama kutusu
        filtre_label = QLabel("🔍 Ara:")
        filtre_label.setAccessibleDescription("font-weight: bold; color: #37474f;")
        filtre_layout.addWidget(filtre_label)
        
        self.arama_input = QLineEdit()
        self.arama_input.setPlaceholderText("Müşteri adı, poliçe no veya şirket ara...")
        self.arama_input.textChanged.connect(self.arama_timer.start)
        filtre_layout.addWidget(self.arama_input)
        
        # Poliçe türü filtresi
        filtre_layout.addWidget(QLabel("Poliçe Türü:"))
        self.filtre_tur_combo = QComboBox()
        self.filtre_tur_combo.addItems([
            "Tümü", "Kasko", "Trafik", "YeşilKart", "İMM", "Konut", "İşyeri", 
            "Dask", "TSS", "ÖSS", "Hayat", "YTS", "FFL", "CMR", 
            "Mesleki Sorumluluk", "Nakliyat"
        ])
        self.filtre_tur_combo.currentTextChanged.connect(self.police_filtrele)
        filtre_layout.addWidget(self.filtre_tur_combo)
        
        # Şirket filtresi
        filtre_layout.addWidget(QLabel("Şirket:"))
        self.filtre_sirket_combo = QComboBox()
        self.filtre_sirket_combo.addItems([
            "Tümü",
            "Aksigorta",
            "Allianz Sigorta",
            "Anadolu Sigorta",
            "AXA Sigorta",
            "Corpus Sigorta",
            "HDI Sigorta",
            "Mapfre Sigorta",
            "Neova Sigorta",
            "Quick Sigorta",
            "Ray Sigorta",
            "Türk Nippon Sigorta",
            "Türkiye Sigorta",
            "Unico Sigorta"
        ])
        self.filtre_sirket_combo.currentTextChanged.connect(self.police_filtrele)
        filtre_layout.addWidget(self.filtre_sirket_combo)
        
        # Temizle butonu
        temizle_btn = QPushButton("🔄 Temizle")
        temizle_btn.clicked.connect(self.filtreleri_temizle)
        temizle_btn.setAccessibleDescription("""
            QPushButton {
                background: #78909c;
                padding: 8px 15px;
            }
            QPushButton:hover {
                background: #546e7a;
            }
        """)
        filtre_layout.addWidget(temizle_btn)
        
        # Yenile butonu
        yenile_btn = QPushButton("🔄 Yenile")
        yenile_btn.clicked.connect(self.police_listesini_guncelle)
        yenile_btn.setAccessibleDescription("""
            QPushButton {
                background: #0d47a1;
                color: white;
                padding: 8px 15px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: #1565c0;
            }
        """)
        filtre_layout.addWidget(yenile_btn)
        
        sag_layout.addWidget(filtre_widget)
        
        # Tablo widget
        self.police_table = QTableWidget()
        self.police_table.setColumnCount(9)
        self.police_table.setHorizontalHeaderLabels([
            "Müşteri", "Poliçe No", "Tür", "Şirket", 
            "Başlangıç", "Bitiş", "Prim (₺)", "Komisyon (₺)", "Satışçı"
        ])
        
        # Çift tıklama eventi
        self.police_table.cellDoubleClicked.connect(self.police_detay_ac)
        
        # Tablo stil ayarları
        self.police_table.setAlternatingRowColors(True)
        self.police_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.police_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.police_table.verticalHeader().setVisible(False)
        
        # Çift tıklama eventi
        self.police_table.itemDoubleClicked.connect(self.police_detay_ac)
        
        # Tüm kolonları eşit genişlikte yap
        header = self.police_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Stretch)
        
        # Sütunları sürüklenebilir yap
        header.setSectionsMovable(True)
        header.setDragEnabled(True)
        header.setDragDropMode(QHeaderView.InternalMove)
        
        self.police_table.setAccessibleDescription("""
            QTableWidget {
                background-color: white;
                border: 2px solid #78909c;
                border-radius: 5px;
                gridline-color: #cfd8dc;
            }
            QTableWidget::item {
                padding: 5px;
                color: #000000;
            }
            QTableWidget::item:selected {
                background-color: #64b5f6;
                color: #000000;
                border: 2px solid #1976d2;
            }
            QTableWidget::item:hover {
                background-color: rgba(100, 181, 246, 0.3);
            }
            QHeaderView::section {
                background-color: #546e7a;
                color: white;
                padding: 8px;
                border: none;
                font-weight: bold;
            }
        """)
        
        sag_layout.addWidget(self.police_table)
        
        splitter.addWidget(sag_widget)
        
        # Splitter oranları (40% form, 60% liste)
        splitter.setSizes([400, 600])
        
        # İlk açılışta listeyi doldur
        self.tum_policeler = []  # Tüm poliçeleri sakla
        self.police_listesini_guncelle()
    
    def setup_yenilemeler_tab(self, tab):
        """Yenilemeler sekmesini oluştur"""
        layout = QVBoxLayout()
        tab.setLayout(layout)
        
        # Başlık ve filtre butonu
        baslik_widget = QWidget()
        baslik_layout = QHBoxLayout()
        baslik_widget.setLayout(baslik_layout)
        
        baslik = QLabel("🔔 Yenileme Takip Sistemi")
        baslik.setAccessibleDescription("""
            font-size: 16pt;
            font-weight: bold;
            color: #0d47a1;
            padding: 15px;
            background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                       stop:0 #bbdefb, stop:1 #90caf9);
            border-radius: 8px;
        """)
        baslik.setAlignment(Qt.AlignCenter)
        baslik_layout.addWidget(baslik)
        
        # Tarih değiştir butonu
        tarih_degistir_btn = QPushButton("⚙️ Tarih Değiştir")
        tarih_degistir_btn.clicked.connect(self.tarih_filtre_ac)
        tarih_degistir_btn.setMinimumWidth(160)
        tarih_degistir_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #1976d2, stop:1 #1565c0);
                color: white;
                font-size: 11pt;
                font-weight: bold;
                padding: 12px;
                border-radius: 5px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #1565c0, stop:1 #0d47a1);
            }
        """)
        baslik_layout.addWidget(tarih_degistir_btn)
        
        layout.addWidget(baslik_widget)
        
        # FİLTRE BÖLÜMÜ
        filtre_widget = QWidget()
        filtre_layout = QHBoxLayout()
        filtre_widget.setLayout(filtre_layout)
        
        # Arama kutusu
        filtre_label = QLabel("🔍 Ara:")
        filtre_label.setAccessibleDescription("font-weight: bold; color: #37474f;")
        filtre_layout.addWidget(filtre_label)
        
        self.yenileme_arama_input = QLineEdit()
        self.yenileme_arama_input.setPlaceholderText("Müşteri adı, poliçe no veya telefon ara...")
        self.yenileme_arama_input.textChanged.connect(self.yenileme_filtrele)
        filtre_layout.addWidget(self.yenileme_arama_input)
        
        # Poliçe türü filtresi
        filtre_layout.addWidget(QLabel("Poliçe Türü:"))
        self.yenileme_tur_combo = QComboBox()
        self.yenileme_tur_combo.addItems([
            "Tümü", "Kasko", "Trafik", "YeşilKart", "İMM", "Konut", "İşyeri", 
            "Dask", "TSS", "ÖSS", "Hayat", "YTS", "FFL", "CMR", 
            "Mesleki Sorumluluk", "Nakliyat"
        ])
        self.yenileme_tur_combo.currentTextChanged.connect(self.yenileme_filtrele)
        filtre_layout.addWidget(self.yenileme_tur_combo)
        
        # Şirket filtresi
        filtre_layout.addWidget(QLabel("Şirket:"))
        self.yenileme_sirket_combo = QComboBox()
        self.yenileme_sirket_combo.addItems([
            "Tümü",
            "Aksigorta",
            "Allianz Sigorta",
            "Anadolu Sigorta",
            "AXA Sigorta",
            "Corpus Sigorta",
            "HDI Sigorta",
            "Mapfre Sigorta",
            "Neova Sigorta",
            "Quick Sigorta",
            "Ray Sigorta",
            "Türk Nippon Sigorta",
            "Türkiye Sigorta",
            "Unico Sigorta"
        ])
        self.yenileme_sirket_combo.currentTextChanged.connect(self.yenileme_filtrele)
        filtre_layout.addWidget(self.yenileme_sirket_combo)
        
        # Durum filtresi
        filtre_layout.addWidget(QLabel("Durum:"))
        self.yenileme_durum_combo = QComboBox()
        self.yenileme_durum_combo.addItems([
            "Tümü", "🔴 Acil", "🟡 Yakın", "🟢 Normal"
        ])
        self.yenileme_durum_combo.currentTextChanged.connect(self.yenileme_filtrele)
        filtre_layout.addWidget(self.yenileme_durum_combo)
        
        # Temizle butonu
        yenileme_temizle_btn = QPushButton("🔄 Temizle")
        yenileme_temizle_btn.clicked.connect(self.yenileme_filtreleri_temizle)
        yenileme_temizle_btn.setAccessibleDescription("""
            QPushButton {
                background: #78909c;
                padding: 8px 15px;
                color: white;
                font-weight: bold;
                border-radius: 4px;
            }
            QPushButton:hover {
                background: #546e7a;
            }
        """)
        filtre_layout.addWidget(yenileme_temizle_btn)
        
        layout.addWidget(filtre_widget)
        
        # Yenileme tablosu
        self.yenileme_table = QTableWidget()
        self.yenileme_table.setColumnCount(9)
        self.yenileme_table.setHorizontalHeaderLabels([
            "Müşteri", "Telefon", "Poliçe No", "Tür", 
            "Şirket", "Bitiş Tarihi", "Kalan Gün", "Satışçı", "Takip Durumu"
        ])
        
        # Tablo stil ayarları
        self.yenileme_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.yenileme_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.yenileme_table.verticalHeader().setVisible(False)
        
        # Çift tıklama - poliçe detayına git
        self.yenileme_table.itemDoubleClicked.connect(self.yenileme_detay_ac)
        
        # Header ayarları
        header = self.yenileme_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Stretch)
        header.setSectionsMovable(True)
        # Tablo CSS stili iptal edildi çünkü arka plan renklerini eziyordu
        self.yenileme_table.setStyleSheet("QTableWidget { gridline-color: #cfd8dc; }")
        
        layout.addWidget(self.yenileme_table)
        
        # Varsayılan filtre değerleri
        self.kalan_gun_limiti = 18
        self.gecen_gun_limiti = 5
        self.tum_yenilemeler = []  # Tüm yenilemeleri sakla
        
        # İlk yükleme
        self.yenilemeleri_yukle()
    
    def tarih_filtre_ac(self):
        """Tarih filtre dialog'unu aç"""
        dialog = TarihFiltreDialog(self, self.kalan_gun_limiti, self.gecen_gun_limiti)
        if dialog.exec():
            # Dialog'dan dönen değerleri al
            self.kalan_gun_limiti = dialog.kalan_gun
            self.gecen_gun_limiti = dialog.gecen_gun
            # Listeyi güncelle
            self.yenilemeleri_yukle()
    
    def yenilemeleri_yukle(self):
        """Yenileme listesini yükle"""
        from datetime import datetime, timedelta
        
        # Filtre değerlerini kullan
        kalan_gun_limiti = self.kalan_gun_limiti
        gecen_gun_limiti = self.gecen_gun_limiti
        
        # Bugünün tarihi
        bugun = datetime.now().date()
        
        # Tarih aralığı hesapla
        # Geçmişe gecen_gun_limiti kadar git
        baslangic_tarih = bugun - timedelta(days=gecen_gun_limiti)
        # Geleceğe kalan_gun_limiti kadar git
        bitis_tarih = bugun + timedelta(days=kalan_gun_limiti)
        
        # Veritabanından çek (Supabase ile)
        policeler = self.db.yenileme_policeleri_getir(
            baslangic_tarih.strftime("%Y-%m-%d"),
            bitis_tarih.strftime("%Y-%m-%d")
        )
        
        # Tüm yenilemeler listesini sakla (filtreleme için)
        self.tum_yenilemeler = []
        for police_dict in policeler:
            bitis_str = police_dict.get('bitis_tarihi', '')
            if not bitis_str:
                continue
            
            bitis_tarih = datetime.strptime(bitis_str.split('T')[0], "%Y-%m-%d").date()
            kalan_gun = (bitis_tarih - bugun).days
            
            # Durum belirle
            if kalan_gun <= 30:
                durum = "acil"
            elif kalan_gun <= 60:
                durum = "yakin"
            else:
                durum = "normal"
            
            # Dict + kalan_gun + durum tuple olarak ekle
            self.tum_yenilemeler.append((police_dict, kalan_gun, durum))
        
        # Filtrelenmiş listeyi göster
        self.yenileme_tabloya_yukle(self.tum_yenilemeler)
    
    def yenileme_tabloya_yukle(self, yenilemeler):
        """Yenilemeleri tabloya yükle"""
        from datetime import datetime
        
        # Bugünün tarihi
        bugun = datetime.now().date()
        
        # Tabloyu temizle
        self.yenileme_table.setRowCount(0)
        
        # MÜŞTERİLERİ CACHE'DEN ÇEK (PERFORMANS İÇİN)
        musteriler_dict = {}
        try:
            tum_musteriler = self.get_musteriler_cached()
            for m in tum_musteriler:
                musteriler_dict[m.get('id')] = m
        except:
            pass
        
        # Tabloya ekle
        for row_idx, yenileme_data in enumerate(yenilemeler):
            # yenileme_data = (police_dict, kalan_gun, durum)
            police = yenileme_data[0]
            kalan_gun = yenileme_data[1]
            yenileme_durumu = police.get('yenileme_durumu', 'Süreç devam ediyor')
            
            self.yenileme_table.insertRow(row_idx)
            
            # Bitiş tarihini parse et
            bitis_str = police.get('bitis_tarihi', '')
            if bitis_str:
                bitis_tarih = datetime.strptime(bitis_str.split('T')[0], "%Y-%m-%d").date()
            else:
                bitis_tarih = bugun
            
            # Satır rengini yenileme durumuna göre belirle - Kullanıcı isteği
            if yenileme_durumu == "Poliçeleşti":
                satir_renk = "#bbf7d0"  # Açık yeşil (okunabilir)
                yazi_renk = "#000000"
            elif yenileme_durumu == "Olumsuz":
                satir_renk = "#fecaca"  # Açık kırmızı (okunabilir)
                yazi_renk = "#000000"
            else:  # Süreç devam ediyor
                satir_renk = "#ffffff"  # Bembeyaz
                yazi_renk = "#000000"
            
            # Müşteri adını al (CACHE'DEN)
            musteri_id = police.get('musteri_id')
            musteri_adi = '-'
            musteri_telefon = '-'
            if musteri_id and musteri_id in musteriler_dict:
                m = musteriler_dict[musteri_id]
                musteri_adi = m.get('ad_soyad', '-')
                musteri_telefon = m.get('telefon', '-')
            
            # Müşteri
            item = QTableWidgetItem(musteri_adi)
            item.setTextAlignment(Qt.AlignCenter)
            item.setBackground(QColor(satir_renk))
            item.setForeground(QColor(yazi_renk))
            self.yenileme_table.setItem(row_idx, 0, item)
            
            # Telefon
            item = QTableWidgetItem(musteri_telefon)
            item.setTextAlignment(Qt.AlignCenter)
            item.setBackground(QColor(satir_renk))
            item.setForeground(QColor(yazi_renk))
            self.yenileme_table.setItem(row_idx, 1, item)
            
            # Poliçe No
            item = QTableWidgetItem(police.get('police_no', '-'))
            item.setTextAlignment(Qt.AlignCenter)
            item.setBackground(QColor(satir_renk))
            item.setForeground(QColor(yazi_renk))
            self.yenileme_table.setItem(row_idx, 2, item)
            
            # Tür
            item = QTableWidgetItem(police.get('sigorta_turu', '-'))
            item.setTextAlignment(Qt.AlignCenter)
            item.setBackground(QColor(satir_renk))
            item.setForeground(QColor(yazi_renk))
            self.yenileme_table.setItem(row_idx, 3, item)
            
            # Şirket
            item = QTableWidgetItem(police.get('sirket', '-'))
            item.setTextAlignment(Qt.AlignCenter)
            item.setBackground(QColor(satir_renk))
            item.setForeground(QColor(yazi_renk))
            self.yenileme_table.setItem(row_idx, 4, item)
            
            # Bitiş tarihi
            tarih_str = bitis_tarih.strftime("%d.%m.%Y")
            item = QTableWidgetItem(tarih_str)
            item.setTextAlignment(Qt.AlignCenter)
            item.setBackground(QColor(satir_renk))
            item.setForeground(QColor(yazi_renk))
            self.yenileme_table.setItem(row_idx, 5, item)
            
            # Kalan gün
            kalan_text = f"{kalan_gun} gün"
            if kalan_gun == 0:
                kalan_text = "⚠️ BUGÜN!"
            elif kalan_gun < 0:
                kalan_text = f"❌ {abs(kalan_gun)} gün GEÇTİ!"
            
            item = QTableWidgetItem(kalan_text)
            item.setTextAlignment(Qt.AlignCenter)
            item.setBackground(QColor(satir_renk))
            item.setForeground(QColor(yazi_renk))
            if kalan_gun <= 7:
                font = item.font()
                font.setBold(True)
                item.setFont(font)
            self.yenileme_table.setItem(row_idx, 6, item)
            
            # Satışçı adını al
            satisci_id = police.get('satisci_id')
            satisci_adi = '-'
            if satisci_id:
                satiscilar = self.get_satiscilar_cached()
                for s in satiscilar:
                    if s.get('id') == satisci_id:
                        satisci_adi = s.get('ad_soyad', '-')
                        break
            
            # Satışçı
            item = QTableWidgetItem(satisci_adi)
            item.setTextAlignment(Qt.AlignCenter)
            item.setBackground(QColor(satir_renk))
            item.setForeground(QColor(yazi_renk))
            self.yenileme_table.setItem(row_idx, 7, item)
            
            # Takip Durumu Dropdown
            durum_combo = QComboBox()
            durum_combo.addItems(["Süreç devam ediyor", "Poliçeleşti", "Olumsuz"])
            durum_combo.setCurrentText(yenileme_durumu)
            
            # Dropdown'un rengini duruma göre ayarla
            if yenileme_durumu == "Poliçeleşti":
                combo_renk = "#bbf7d0"  # Yeşil
            elif yenileme_durumu == "Olumsuz":
                combo_renk = "#fecaca"  # Kırmızı
            else:  # Süreç devam ediyor
                combo_renk = "#ffffff"  # Beyaz
            
            durum_combo.setStyleSheet(f"""
                QComboBox {{
                    padding: 8px;
                    border: none;
                    border-radius: 4px;
                    font-weight: bold;
                    background-color: {combo_renk};
                    color: #263238;
                }}
                QComboBox:hover {{
                    background-color: {combo_renk};
                    opacity: 0.9;
                }}
                QComboBox::drop-down {{
                    border: none;
                    padding-right: 5px;
                }}
                QComboBox QAbstractItemView {{
                    background-color: white;
                    color: #000000;
                    selection-background-color: #1976d2;
                    selection-color: white;
                    border: 2px solid #1976d2;
                    padding: 5px;
                }}
                QComboBox QAbstractItemView::item {{
                    color: #000000;
                    background-color: white;
                    padding: 8px;
                    min-height: 25px;
                }}
                QComboBox QAbstractItemView::item:selected {{
                    background-color: #1976d2;
                    color: white;
                }}
                QComboBox QAbstractItemView::item:hover {{
                    background-color: #e3f2fd;
                    color: #000000;
                }}
            """)
            
            # Police ID'yi data olarak sakla
            durum_combo.setProperty("police_id", police.get('id'))
            durum_combo.currentTextChanged.connect(self.yenileme_durum_degisti)
            
            self.yenileme_table.setCellWidget(row_idx, 8, durum_combo)
        
        self.yenileme_table.resizeRowsToContents()
    
    def yenileme_durum_degisti(self, yeni_durum):
        """Yenileme durumu değiştiğinde çağrılır - HIZLI GÜNCELLEME"""
        # ComboBox'ı bul
        combo = self.sender()
        police_id = combo.property("police_id")
        
        if not police_id:
            return
        
        # Veritabanını güncelle
        success, message = self.db.yenileme_durumu_guncelle(police_id, yeni_durum)
        
        if success:
            # CACHE GÜNCELLEMESİ: tum_yenilemeler listesini de güncelle (temizle butonu için)
            if hasattr(self, 'tum_yenilemeler'):
                for i in range(len(self.tum_yenilemeler)):
                    if self.tum_yenilemeler[i][0].get('id') == police_id:
                        self.tum_yenilemeler[i][0]['yenileme_durumu'] = yeni_durum
                        break
                        
            # PERFORMANS: Tüm listeyi yenilemek yerine sadece o satırın rengini güncelle
            # Satırı bul
            for row in range(self.yenileme_table.rowCount()):
                widget = self.yenileme_table.cellWidget(row, 8)  # Durum combo sütunu
                if widget and widget.property("police_id") == police_id:
                    # Yeni rengi belirle
                    if yeni_durum == "Poliçeleşti":
                        satir_renk = "#bbf7d0"  # Yeşil
                        combo_renk = "#bbf7d0"
                    elif yeni_durum == "Olumsuz":
                        satir_renk = "#fecaca"  # Kırmızı
                        combo_renk = "#fecaca"
                    else:  # Süreç devam ediyor
                        satir_renk = "#ffffff"  # Beyaz
                        combo_renk = "#ffffff"
                    
                    # Satırdaki tüm hücrelerin rengini güncelle
                    for col in range(self.yenileme_table.columnCount()):
                        item = self.yenileme_table.item(row, col)
                        if item:
                            item.setBackground(QColor(satir_renk))
                    
                    # ComboBox rengini güncelle
                    combo.setStyleSheet(f"""
                        QComboBox {{
                            padding: 8px;
                            border: none;
                            border-radius: 4px;
                            font-weight: bold;
                            background-color: {combo_renk};
                            color: #263238;
                        }}
                        QComboBox:hover {{
                            background-color: {combo_renk};
                            opacity: 0.9;
                        }}
                        QComboBox::drop-down {{
                            border: none;
                            padding-right: 5px;
                        }}
                        QComboBox QAbstractItemView {{
                            background-color: white;
                            color: #000000;
                            selection-background-color: #1976d2;
                            selection-color: white;
                            border: 2px solid #1976d2;
                            padding: 5px;
                        }}
                        QComboBox QAbstractItemView::item {{
                            color: #000000;
                            background-color: white;
                            padding: 8px;
                            min-height: 25px;
                        }}
                        QComboBox QAbstractItemView::item:selected {{
                            background-color: #1976d2;
                            color: white;
                        }}
                        QComboBox QAbstractItemView::item:hover {{
                            background-color: #e3f2fd;
                            color: #000000;
                        }}
                    """)
                    break
            
            print(f"[OK] Yenileme durumu guncellendi: {yeni_durum}")
        else:
            QMessageBox.warning(self, "Hata", message)
    
    def yenileme_filtrele(self):
        """Yenileme listesini filtrele"""
        arama_metni = self.yenileme_arama_input.text().lower()
        tur_filtre = self.yenileme_tur_combo.currentText()
        sirket_filtre = self.yenileme_sirket_combo.currentText()
        durum_filtre = self.yenileme_durum_combo.currentText()
        
        # Filtreleme yap
        filtrelenmis = []
        for yenileme in self.tum_yenilemeler:
            # yenileme = (police_dict, kalan_gun, durum)
            police = yenileme[0]
            kalan_gun = yenileme[1]
            durum = yenileme[2]
            
            # Müşteri bilgilerini al
            musteri_id = police.get('musteri_id')
            musteri_adi = ''
            musteri_telefon = ''
            if musteri_id:
                musteriler = self.get_musteriler_cached()
                for m in musteriler:
                    if m.get('id') == musteri_id:
                        musteri_adi = m.get('ad_soyad', '')
                        musteri_telefon = m.get('telefon', '')
                        break
            
            # Arama metni kontrolü (müşteri, telefon, poliçe no)
            arama_uygun = True
            if arama_metni:
                police_no = str(police.get('police_no', '')).lower()
                arama_uygun = (arama_metni in musteri_adi.lower() or 
                              arama_metni in musteri_telefon.lower() or 
                              arama_metni in police_no)
            
            # Tür filtresi kontrolü
            tur_uygun = (tur_filtre == "Tümü" or police.get('sigorta_turu') == tur_filtre)
            
            # Şirket filtresi kontrolü
            sirket_uygun = (sirket_filtre == "Tümü" or police.get('sirket') == sirket_filtre)
            
            # Durum filtresi kontrolü
            durum_uygun = True
            if durum_filtre == "🔴 Acil":
                durum_uygun = (durum == "acil")
            elif durum_filtre == "🟡 Yakın":
                durum_uygun = (durum == "yakin")
            elif durum_filtre == "🟢 Normal":
                durum_uygun = (durum == "normal")
            
            # Tüm koşullar sağlanıyorsa ekle
            if arama_uygun and tur_uygun and sirket_uygun and durum_uygun:
                filtrelenmis.append(yenileme)
        
        # Filtrelenmiş listeyi tabloya yükle
        self.yenileme_tabloya_yukle(filtrelenmis)
    
    def yenileme_filtreleri_temizle(self):
        """Tüm yenileme filtrelerini temizle"""
        self.yenileme_arama_input.clear()
        self.yenileme_tur_combo.setCurrentIndex(0)
        self.yenileme_sirket_combo.setCurrentIndex(0)
        self.yenileme_durum_combo.setCurrentIndex(0)
        self.yenileme_tabloya_yukle(self.tum_yenilemeler)
    
    def yenileme_detay_ac(self, item):
        """Yenileme tablosundan poliçe detayını aç"""
        row = item.row()
        police_no = self.yenileme_table.item(row, 3).text()
        
        # Detay penceresini aç
        dialog = PoliceDetayDialog(self, police_no, self.db)
        if dialog.exec():
            # Dialog kapandığında tüm listeleri güncelle
            self.tum_listeleri_guncelle()
    
    def setup_raporlar_tab(self, tab):
        """Raporlar sekmesini oluştur"""
        # Ana layout
        main_layout = QHBoxLayout()
        tab.setLayout(main_layout)
        
        # Splitter ile sol ve sağ bölüm
        splitter = QSplitter(Qt.Horizontal)
        main_layout.addWidget(splitter)
        
        # SOL TARAF - FİLTRELER
        sol_widget = QWidget()
        sol_layout = QVBoxLayout()
        sol_widget.setLayout(sol_layout)
        
        # Scroll area
        scroll = QScrollArea()
        scroll.setWidget(sol_widget)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        splitter.addWidget(scroll)
        
        # Başlık
        baslik = QLabel("🔍 Filtreler")
        baslik.setAccessibleDescription("""
            font-size: 14pt;
            font-weight: bold;
            color: #0d47a1;
            padding: 10px;
            background-color: #bbdefb;
            border-radius: 5px;
        """)
        baslik.setAlignment(Qt.AlignCenter)
        sol_layout.addWidget(baslik)
        
        # Filtre formu
        form = QFormLayout()
        
        # Tarih filtre seçimi
        tarih_label = QLabel("📅 Tarih Filtresi:")
        tarih_label.setAccessibleDescription("font-weight: bold; margin-top: 10px;")
        form.addRow(tarih_label)
        
        self.rapor_tarih_tip_combo = QComboBox()
        self.rapor_tarih_tip_combo.addItems(["Poliçe Başlangıç Tarihi", "Poliçe Bitiş Tarihi"])
        form.addRow("Filtre Türü:", self.rapor_tarih_tip_combo)
        
        self.rapor_tarih_baslangic = QDateEdit()
        self.rapor_tarih_baslangic.setCalendarPopup(True)
        self.rapor_tarih_baslangic.setDate(QDate.currentDate().addMonths(-1))
        self.rapor_tarih_baslangic.setDisplayFormat("dd.MM.yyyy")
        form.addRow("Başlangıç:", self.rapor_tarih_baslangic)
        
        self.rapor_tarih_bitis = QDateEdit()
        self.rapor_tarih_bitis.setCalendarPopup(True)
        self.rapor_tarih_bitis.setDate(QDate.currentDate())
        self.rapor_tarih_bitis.setDisplayFormat("dd.MM.yyyy")
        form.addRow("Bitiş:", self.rapor_tarih_bitis)
        
        # Müşteri
        musteri_label = QLabel("👤 Müşteri:")
        musteri_label.setAccessibleDescription("font-weight: bold; margin-top: 10px;")
        form.addRow(musteri_label)
        
        self.rapor_musteri_input = QLineEdit()
        form.addRow(self.rapor_musteri_input)
        
        # Satışçı
        satisci_label = QLabel("👨‍💼 Satışçı:")
        satisci_label.setAccessibleDescription("font-weight: bold; margin-top: 10px;")
        form.addRow(satisci_label)
        
        self.rapor_satisci_combo = QComboBox()
        self.rapor_satisci_combo.addItem("Tümü")
        satiscilar = self.get_satiscilar_cached()
        for s in satiscilar:
            self.rapor_satisci_combo.addItem(s.get('ad_soyad'), s.get('id'))
        form.addRow(self.rapor_satisci_combo)
        
        # Poliçe türü
        tur_label = QLabel("📋 Poliçe Türü:")
        tur_label.setAccessibleDescription("font-weight: bold; margin-top: 10px;")
        form.addRow(tur_label)
        
        self.rapor_tur_combo = QComboBox()
        self.rapor_tur_combo.addItems([
            "Tümü", "Kasko", "Trafik", "YeşilKart", "İMM", "Konut", "İşyeri", 
            "Dask", "TSS", "ÖSS", "Hayat", "YTS", "FFL", "CMR", 
            "Mesleki Sorumluluk", "Nakliyat"
        ])
        form.addRow(self.rapor_tur_combo)
        
        # Şirket
        sirket_label = QLabel("🏢 Şirket:")
        sirket_label.setAccessibleDescription("font-weight: bold; margin-top: 10px;")
        form.addRow(sirket_label)
        
        self.rapor_sirket_combo = QComboBox()
        self.rapor_sirket_combo.addItems([
            "Tümü",
            "Aksigorta",
            "Allianz Sigorta",
            "Anadolu Sigorta",
            "AXA Sigorta",
            "Corpus Sigorta",
            "HDI Sigorta",
            "Mapfre Sigorta",
            "Neova Sigorta",
            "Quick Sigorta",
            "Ray Sigorta",
            "Türk Nippon Sigorta",
            "Türkiye Sigorta",
            "Unico Sigorta"
        ])
        form.addRow(self.rapor_sirket_combo)
        
        sol_layout.addLayout(form)
        
        # Butonlar
        rapor_olustur_btn = QPushButton("📊 RAPOR OLUŞTUR")
        rapor_olustur_btn.clicked.connect(self.rapor_olustur)
        rapor_olustur_btn.setMinimumHeight(50)
        rapor_olustur_btn.setAccessibleDescription("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #1976d2, stop:1 #1565c0);
                color: white;
                font-size: 12pt;
                font-weight: bold;
                padding: 12px;
                border-radius: 5px;
                margin-top: 15px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #1565c0, stop:1 #0d47a1);
            }
        """)
        sol_layout.addWidget(rapor_olustur_btn)
        
        temizle_btn = QPushButton("🔄 Temizle")
        temizle_btn.clicked.connect(self.rapor_filtreleri_temizle)
        temizle_btn.setAccessibleDescription("""
            QPushButton {
                background: #78909c;
                color: white;
                font-weight: bold;
                padding: 10px;
                border-radius: 5px;
            }
            QPushButton:hover {
                background: #546e7a;
            }
        """)
        sol_layout.addWidget(temizle_btn)
        sol_layout.addStretch()
        
        # SAĞ TARAF - RAPOR SONUÇLARI
        sag_widget = QWidget()
        sag_layout = QVBoxLayout()
        sag_widget.setLayout(sag_layout)
        
        # Başlık
        rapor_baslik = QLabel("📊 Rapor Sonuçları")
        rapor_baslik.setAccessibleDescription("""
            font-size: 14pt;
            font-weight: bold;
            color: #0d47a1;
            padding: 10px;
            background-color: #bbdefb;
            border-radius: 5px;
        """)
        rapor_baslik.setAlignment(Qt.AlignCenter)
        sag_layout.addWidget(rapor_baslik)
        
        # ÖZET BİLGİLER (Kompakt)
        ozet_layout = QHBoxLayout()
        
        # Toplam Poliçe
        self.ozet_adet = QLabel("0")
        ozet_adet_box = self.create_ozet_box_compact("📝", self.ozet_adet, "#e3f2fd")
        ozet_layout.addWidget(ozet_adet_box)
        
        # Toplam Prim
        self.ozet_prim = QLabel("0 ₺")
        ozet_prim_box = self.create_ozet_box_compact("💰", self.ozet_prim, "#fff9c4")
        ozet_layout.addWidget(ozet_prim_box)
        
        # Toplam Komisyon
        self.ozet_komisyon = QLabel("0 ₺")
        ozet_komisyon_box = self.create_ozet_box_compact("💵", self.ozet_komisyon, "#c8e6c9")
        ozet_layout.addWidget(ozet_komisyon_box)
        
        sag_layout.addLayout(ozet_layout)
        
        # RAPOR TABLOSU
        self.rapor_table = QTableWidget()
        self.rapor_table.setColumnCount(10)
        self.rapor_table.setHorizontalHeaderLabels([
            "Tanzim", "Müşteri", "Poliçe No", "Tür", "Şirket",
            "Başlangıç", "Bitiş", "Prim (₺)", "Komisyon (₺)", "Satışçı"
        ])
        
        # Tablo ayarları
        self.rapor_table.setAlternatingRowColors(True)
        self.rapor_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.rapor_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.rapor_table.verticalHeader().setVisible(False)
        
        # Çift tıklama
        self.rapor_table.itemDoubleClicked.connect(self.rapor_detay_ac)
        
        # Header
        header = self.rapor_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Stretch)
        header.setSectionsMovable(True)
        
        self.rapor_table.setAccessibleDescription("""
            QTableWidget {
                background-color: white;
                border: 2px solid #78909c;
                border-radius: 5px;
                gridline-color: #cfd8dc;
            }
            QTableWidget::item {
                padding: 5px;
                color: #000000;
            }
            QTableWidget::item:selected {
                background-color: #64b5f6;
                color: #000000;
                border: 2px solid #1976d2;
            }
            QTableWidget::item:hover {
                background-color: rgba(100, 181, 246, 0.3);
            }
            QHeaderView::section {
                background-color: #546e7a;
                color: white;
                padding: 8px;
                border: none;
                font-weight: bold;
            }
        """)
        
        sag_layout.addWidget(self.rapor_table)
        splitter.addWidget(sag_widget)
        
        # Splitter oranları (30% filtre, 70% rapor)
        splitter.setSizes([300, 700])
    
    def create_ozet_box_compact(self, icon, label_widget, renk):
        """Kompakt özet bilgi kutusu"""
        box = QWidget()
        box_layout = QVBoxLayout()
        box.setLayout(box_layout)
        
        icon_label = QLabel(icon)
        icon_label.setAccessibleDescription("font-size: 18pt;")
        icon_label.setAlignment(Qt.AlignCenter)
        box_layout.addWidget(icon_label)
        
        label_widget.setAccessibleDescription(f"""
            font-size: 14pt;
            font-weight: bold;
            color: #0d47a1;
            padding: 2px;
        """)
        label_widget.setAlignment(Qt.AlignCenter)
        box_layout.addWidget(label_widget)
        
        # Açıklama metni
        if icon == "📝":
            aciklama = "Toplam Poliçe"
        elif icon == "💰":
            aciklama = "Toplam Prim"
        else:
            aciklama = "Toplam Komisyon"
        
        aciklama_label = QLabel(aciklama)
        aciklama_label.setAccessibleDescription("font-size: 9pt; color: #546e7a;")
        aciklama_label.setAlignment(Qt.AlignCenter)
        box_layout.addWidget(aciklama_label)
        
        box.setAccessibleDescription(f"""
            QWidget {{
                background-color: {renk};
                border: 2px solid #1976d2;
                border-radius: 8px;
                padding: 8px;
            }}
        """)
        
        return box
    
    def rapor_olustur(self):
        """Rapor oluştur"""
        # Filtreleri al
        tarih_tip = self.rapor_tarih_tip_combo.currentText()
        tarih_baslangic = self.rapor_tarih_baslangic.date().toString("yyyy-MM-dd")
        tarih_bitis = self.rapor_tarih_bitis.date().toString("yyyy-MM-dd")
        musteri_ara = self.rapor_musteri_input.text().strip().lower()
        satisci_filtre = self.rapor_satisci_combo.currentText()
        tur_filtre = self.rapor_tur_combo.currentText()
        sirket_filtre = self.rapor_sirket_combo.currentText()
        
        # Tüm poliçeleri çek
        policeler = self.db.police_listesi_getir()
        
        # Filtreleme
        filtered_policeler = []
        for p in policeler:
            # p formatı: (musteri_ad, police_no, sigorta_turu, sirket, baslangic, bitis, prim, komisyon, satisci)
            musteri_ad, police_no, sigorta_turu, sirket, baslangic, bitis, prim, komisyon, satisci = p
            
            # Müşteri filtresi
            if musteri_ara and musteri_ara not in musteri_ad.lower():
                continue
            
            # Satışçı filtresi
            if satisci_filtre != "Tümü" and satisci != satisci_filtre:
                continue
            
            # Tür filtresi
            if tur_filtre != "Tümü" and sigorta_turu != tur_filtre:
                continue
            
            # Şirket filtresi
            if sirket_filtre != "Tümü" and sirket != sirket_filtre:
                continue
            
            # Tarih filtresi
            if tarih_tip == "Poliçe Başlangıç Tarihi":
                if not (tarih_baslangic <= baslangic <= tarih_bitis):
                    continue
            elif tarih_tip == "Poliçe Bitiş Tarihi":
                if not (tarih_baslangic <= bitis <= tarih_bitis):
                    continue
            # Tanzim tarihi filtresini şimdilik atlıyoruz (police_listesi_getir'de yok)
            
            # Tuple'ı rapor formatına çevir (kayit_tarihi placeholder olarak baslangic kullanılıyor)
            filtered_policeler.append((
                baslangic,  # kayit_tarihi yerine
                musteri_ad,
                police_no,
                sigorta_turu,
                sirket,
                baslangic,
                bitis,
                prim,
                komisyon,
                satisci
            ))
        
        policeler = filtered_policeler
        
        # Tabloyu temizle
        self.rapor_table.setRowCount(0)
        
        # Özet hesapla
        toplam_adet = len(policeler)
        toplam_prim = sum(p[7] for p in policeler if p[7])
        toplam_komisyon = sum(p[8] for p in policeler if p[8])
        
        # Özet bilgileri güncelle
        self.ozet_adet.setText(str(toplam_adet))
        self.ozet_prim.setText(f"{toplam_prim:,.2f} ₺")
        self.ozet_komisyon.setText(f"{toplam_komisyon:,.2f} ₺")
        
        # Tabloya ekle
        for row_idx, police in enumerate(policeler):
            self.rapor_table.insertRow(row_idx)
            
            for col_idx, value in enumerate(police):
                # Tarihleri formatla
                if col_idx in [0, 5, 6] and value:
                    try:
                        if col_idx == 0:  # Kayıt tarihi (timestamp)
                            tarih = datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
                        else:  # Diğer tarihler
                            tarih = datetime.strptime(value, "%Y-%m-%d")
                        value = tarih.strftime("%d.%m.%Y")
                    except:
                        pass
                
                # Tutarları formatla
                if col_idx in [7, 8] and value:
                    value = f"{float(value):,.2f}"
                
                item = QTableWidgetItem(str(value) if value else "-")
                item.setTextAlignment(Qt.AlignCenter)
                self.rapor_table.setItem(row_idx, col_idx, item)
        
        self.rapor_table.resizeRowsToContents()
    
    def rapor_filtreleri_temizle(self):
        """Rapor filtrelerini temizle"""
        self.rapor_tarih_tip_combo.setCurrentIndex(0)
        self.rapor_tarih_baslangic.setDate(QDate.currentDate().addMonths(-1))
        self.rapor_tarih_bitis.setDate(QDate.currentDate())
        self.rapor_musteri_input.clear()
        self.rapor_satisci_combo.setCurrentIndex(0)
        self.rapor_tur_combo.setCurrentIndex(0)
        self.rapor_sirket_combo.setCurrentIndex(0)
        self.rapor_table.setRowCount(0)
        self.ozet_adet.setText("0")
        self.ozet_prim.setText("0 ₺")
        self.ozet_komisyon.setText("0 ₺")
    
    def rapor_detay_ac(self, item):
        """Rapor tablosundan poliçe detayını aç"""
        row = item.row()
        police_no = self.rapor_table.item(row, 2).text()
        
        # Detay penceresini aç
        dialog = PoliceDetayDialog(self, police_no, self.db)
        if dialog.exec():
            # Dialog kapandığında tüm listeleri güncelle
            self.tum_listeleri_guncelle()
            # Eğer rapor sekmesi aktifse raporu da güncelle
            if hasattr(self, 'rapor_table') and self.rapor_table.isVisible():
                self.rapor_olustur()
    
    def satiscilari_yukle(self):
        """Satışçıları combo box'a yükle"""
        self.satisci_combo.clear()
        satiscilar = self.get_satiscilar_cached()
        for s in satiscilar:
            self.satisci_combo.addItem(s.get('ad_soyad'), s.get('id'))
    
    def baslangic_tarihi_degisti(self, tarih):
        """Başlangıç tarihi değiştiğinde bitiş tarihini otomatik ayarla"""
        # Bitiş tarihini 1 yıl sonraya ayarla
        self.bitis_tarihi.setDate(tarih.addYears(1))
    
    def ana_form_komisyon_hesapla(self):
        """Ana formda komisyonu Trafik/Dask %10, diğerleri %15 olarak hesapla"""
        try:
            prim_text = self.prim_tutari_input.text().replace('.', '').replace(',', '.')
            if not prim_text:
                self.komisyon_goster_label.setText("0.00 ₺")
                return
            prim = float(prim_text)
            sigorta_turu = self.sigorta_turu_combo.currentText()
            if sigorta_turu == "Seçiniz":
                self.komisyon_goster_label.setText("0.00 ₺")
                return
            oran = get_komisyon_orani(sigorta_turu)
            komisyon = prim * oran
            self.komisyon_goster_label.setText(f"{komisyon:,.2f} ₺")
        except:
            self.komisyon_goster_label.setText("0.00 ₺")
    
    def kaydet(self):
        """Müşteri ve poliçe bilgilerini kaydet"""
        # Müşteri bilgilerini al
        ad_soyad = self.ad_soyad_input.text().strip()
        tc_no = self.tc_no_input.text().strip()
        telefon = self.telefon_input.text().strip()
        email = self.email_input.text().strip()
        adres = ""  # Adres kaldırıldı
        
        # Poliçe bilgilerini al
        police_no = self.police_no_input.text().strip()
        sigorta_turu = self.sigorta_turu_combo.currentText()
        sirket = self.sirket_combo.currentText()
        baslangic = self.baslangic_tarihi.date().toString("yyyy-MM-dd")
        bitis = self.bitis_tarihi.date().toString("yyyy-MM-dd")
        prim_tutari = self.prim_tutari_input.text().strip()
        plaka = self.plaka_input.text().strip()
        belge_seri = self.belge_seri_input.text().strip()
        aciklama = self.aciklama_input.toPlainText().strip()
        
        # Validasyon
        if not ad_soyad:
            QMessageBox.warning(self, "Uyarı", "Lütfen müşteri adı soyadı giriniz!")
            return
        
        if not tc_no or len(tc_no) != 11:
            QMessageBox.warning(self, "Uyarı", "Lütfen geçerli bir TC No giriniz!")
            return
        
        if not police_no:
            QMessageBox.warning(self, "Uyarı", "Lütfen poliçe numarası giriniz!")
            return
        
        if sigorta_turu == "Seçiniz":
            QMessageBox.warning(self, "Uyarı", "Lütfen sigorta türünü seçiniz!")
            return
        
        if sirket == "Seçiniz":
            QMessageBox.warning(self, "Uyarı", "Lütfen sigorta şirketini seçiniz!")
            return
        
        # Önce müşteriyi ekle
        print(f"\n[MUSTERI] Ekleniyor: {ad_soyad} - TC: {tc_no}")
        success, message = self.db.musteri_ekle(ad_soyad, tc_no, telefon, email, adres)
        print(f"[MUSTERI] Sonuc: success={success}, message={message}")
        
        # Müşteri zaten varsa sorun değil, ID'sini alalım
        # "zaten kayıtlı", "already exists", "duplicate" gibi mesajlar kabul edilir
        if not success and "zaten" not in message.lower() and "already" not in message.lower() and "duplicate" not in message.lower() and "unique" not in message.lower():
            print(f"[HATA] Musteri eklenemedi: {message}")
            QMessageBox.critical(self, "Hata", f"Müşteri eklenemedi:\n{message}")
            return
        
        # Cache'i yenile - yeni müşteri cache'de olsun
        print(f"[CACHE] Yenileniyor...")
        self.invalidate_cache()
        
        # Müşteri ID'sini al (Supabase ile - DICT FORMAT)
        print(f"[MUSTERI] ID araniyor: TC={tc_no}")
        musteriler = self.get_musteriler_cached()
        print(f"[MUSTERI] Toplam musteri sayisi: {len(musteriler)}")
        
        musteri_id = None
        for m in musteriler:
            if m.get('tc_no') == tc_no:
                musteri_id = m.get('id')
                print(f"[OK] Musteri bulundu! ID={musteri_id}")
                break
        
        if not musteri_id:
            print(f"[HATA] Musteri ID bulunamadi! TC: {tc_no}")
            print(f"Mevcut müşteriler: {[m.get('tc_no') for m in musteriler[:5]]}")
            QMessageBox.critical(self, "Hata", f"Müşteri ID alınamadı!\nTC: {tc_no}\n\nLütfen ekran görüntüsünü gönderin.")
            return
        
        # Poliçeyi ekle
        try:
            # Türkçe format desteği: 1.000,50 → 1000.50
            prim_text = prim_tutari.replace('.', '').replace(',', '.')
            prim = float(prim_text) if prim_text else 0.0
            
            # Maksimum değer kontrolü (DECIMAL(12,2) limiti)
            if prim > 9999999999.99:
                QMessageBox.warning(self, "Uyarı", "Prim tutarı çok büyük! Maksimum: 9.999.999.999,99 TL")
                return
            
            # Komisyon otomatik hesaplama (Trafik/Dask %10, diğerleri %15)
            oran = get_komisyon_orani(sigorta_turu)
            komisyon = prim * oran
        except ValueError:
            QMessageBox.warning(self, "Uyarı", "Lütfen geçerli tutar giriniz!\nÖrnek: 5000 veya 5000,50")
            return
        
        # Satışçı ID'sini al
        satisci_id = self.satisci_combo.currentData()
        
        # Ödeme şeklini al
        odeme_sekli = self.odeme_sekli_combo.currentText()
        
        print(f"\n[POLICE] Ekleniyor:")
        print(f"   Musteri ID: {musteri_id}")
        print(f"   Police No: {police_no}")
        print(f"   Tur: {sigorta_turu}")
        print(f"   Sirket: {sirket}")
        print(f"   Prim: {prim}")
        print(f"   Komisyon: {komisyon}")
        
        success, message = self.db.police_ekle(
            musteri_id, police_no, sigorta_turu, sirket,
            baslangic, bitis, prim, komisyon, aciklama, satisci_id, odeme_sekli,
            plaka, belge_seri, ''
        )
        
        print(f"[POLICE] Sonuc: success={success}, message={message}\n")
        
        if success:
            QMessageBox.information(self, "Başarılı", "Müşteri ve poliçe başarıyla kaydedildi!")
            self.tum_listeleri_guncelle()  # Tüm listeleri güncelle
            self.formu_temizle()
        else:
            print(f"[HATA] {message}")
            QMessageBox.critical(self, "Hata", f"Poliçe eklenemedi:\n\n{message}")
    
    def tum_listeleri_guncelle(self):
        """Tüm ekranlardaki listeleri güncelle (poliçe ekleme/silme/güncelleme sonrası)"""
        # Cache'i invalidate et - yeni veriler gelsin
        self.invalidate_cache()
        
        # Poliçe Giriş listesini güncelle
        self.police_listesini_guncelle()
        
        # Filtreleri temizle - yeni eklenen poliçe görünsün
        if hasattr(self, 'arama_input'):
            self.filtreleri_temizle()
        
        # Diğer tablardaki listeleri güncelle (eğer oluşturulduysa)
        if hasattr(self, 'yenileme_table'):
            self.yenilemeleri_yukle()
        
        if hasattr(self, 'finans_table'):
            self.finans_listesini_yukle()
        
    
    def police_listesini_guncelle(self):
        """Poliçe listesini veritabanından çek ve tabloya yükle"""
        # Supabase'den poliçeleri çek
        self.tum_policeler = self.db.police_listesi_getir()
        self.tabloya_yukle(self.tum_policeler)

    
    def tabloya_yukle(self, policeler):
        """Poliçeleri tabloya yükle"""
        from datetime import datetime
        
        # Önce tabloyu temizle
        self.police_table.setRowCount(0)
        
        # Bugünün tarihi
        bugun = datetime.now().date()
        
        # Tabloya ekle
        for row_idx, police in enumerate(policeler):
            self.police_table.insertRow(row_idx)
            
            # Bitiş tarihini kontrol et (index 5)
            bitis_str = police[5]
            try:
                bitis_tarih = datetime.strptime(bitis_str, "%Y-%m-%d").date()
                kalan_gun = (bitis_tarih - bugun).days
                
                # Satır rengini kalan güne göre belirle - Daha canlı renkler
                if kalan_gun < 0:
                    satir_renk = "#ff8a80"  # Daha canlı kırmızı - Süresi geçmiş
                    yazi_renk = "#000000"  # Siyah yazı
                elif kalan_gun <= 30:
                    satir_renk = "#ffab91"  # Daha canlı turuncu - Acil
                    yazi_renk = "#000000"  # Siyah yazı
                elif kalan_gun <= 60:
                    satir_renk = "#fff59d"  # Daha canlı sarı - Yakın
                    yazi_renk = "#000000"  # Siyah yazı
                else:
                    satir_renk = "#ffffff"  # Beyaz - Normal
                    yazi_renk = "#000000"  # Siyah yazı
            except:
                satir_renk = "#ffffff"  # Hata durumunda beyaz
                yazi_renk = "#000000"
            
            for col_idx, value in enumerate(police):
                # Tarihleri formatla
                if col_idx in [4, 5] and value:  # Tarih kolonları
                    try:
                        tarih = datetime.strptime(value, "%Y-%m-%d")
                        value = tarih.strftime("%d.%m.%Y")
                    except:
                        pass
                
                # Tutarları formatla (Prim ve Komisyon)
                if col_idx in [6, 7] and value:  # Prim ve Komisyon tutarları
                    value = f"{float(value):,.2f}"
                
                item = QTableWidgetItem(str(value) if value else "-")
                item.setTextAlignment(Qt.AlignCenter)
                item.setBackground(QColor(satir_renk))  # Arka plan rengini uygula
                item.setForeground(QColor(yazi_renk))  # Metin rengini uygula
                self.police_table.setItem(row_idx, col_idx, item)
        
        # Satır sayısını göster
        self.police_table.resizeRowsToContents()
    
    def police_filtrele(self):
        """Poliçeleri filtrele"""
        arama_metni = self.arama_input.text().lower()
        tur_filtre = self.filtre_tur_combo.currentText()
        sirket_filtre = self.filtre_sirket_combo.currentText()
        
        # Filtreleme yap
        filtrelenmis = []
        for police in self.tum_policeler:
            # Arama metni kontrolü (müşteri, poliçe no, şirket)
            arama_uygun = True
            if arama_metni:
                musteri = str(police[0]).lower()
                police_no = str(police[1]).lower()
                sirket = str(police[3]).lower()
                arama_uygun = (arama_metni in musteri or 
                              arama_metni in police_no or 
                              arama_metni in sirket)
            
            # Tür filtresi kontrolü
            tur_uygun = (tur_filtre == "Tümü" or police[2] == tur_filtre)
            
            # Şirket filtresi kontrolü
            sirket_uygun = (sirket_filtre == "Tümü" or police[3] == sirket_filtre)
            
            # Tüm koşullar sağlanıyorsa ekle
            if arama_uygun and tur_uygun and sirket_uygun:
                filtrelenmis.append(police)
        
        # Filtrelenmiş listeyi tabloya yükle
        self.tabloya_yukle(filtrelenmis)
    
    def filtreleri_temizle(self):
        """Tüm filtreleri temizle"""
        self.arama_input.clear()
        self.filtre_tur_combo.setCurrentIndex(0)
        self.filtre_sirket_combo.setCurrentIndex(0)
        self.tabloya_yukle(self.tum_policeler)
    
    
    def police_detay_ac(self, row, column):
        """Poliçe detay penceresini aç (çift tıklama)"""
        try:
            # Poliçe no'sunu al
            police_no_item = self.police_table.item(row, 1)  # Poliçe No kolonu
            if not police_no_item:
                return
            
            police_no = police_no_item.text()
            
            # Poliçe verisini direkt Supabase'den al (DICT FORMAT)
            police_data = self.db.police_no_ile_getir(police_no)
            
            if not police_data:
                QMessageBox.warning(self, "Uyarı", "Poliçe bulunamadı!")
                return
            
            # Detay dialogunu aç
            dialog = PoliceDetayDialog(self, police_data, self.db)
            if dialog.exec():
                # Dialog onaylandı, listeleri güncelle
                self.tum_listeleri_guncelle()
                
        except Exception as e:
            QMessageBox.critical(self, "Hata", f"Poliçe detayı açılamadı: {str(e)}")
    
    def formu_temizle(self):
        """Form alanlarını temizle"""
        self.ad_soyad_input.clear()
        self.tc_no_input.clear()
        self.telefon_input.clear()
        self.email_input.clear()
        self.police_no_input.clear()
        self.sigorta_turu_combo.setCurrentIndex(0)
        self.sirket_combo.setCurrentIndex(0)
        self.baslangic_tarihi.setDate(QDate.currentDate())
        self.bitis_tarihi.setDate(QDate.currentDate().addYears(1))
        self.prim_tutari_input.clear()
        self.plaka_input.clear()
        self.belge_seri_input.clear()
        self.komisyon_goster_label.setText("0.00 ₺")
        self.aciklama_input.clear()
        self.odeme_sekli_combo.setCurrentIndex(0)
        self.satisci_combo.setCurrentIndex(0)
        self.ad_soyad_input.setFocus()
    
    def setup_finans_tab(self, tab):
        """Finans sekmesini oluştur - Nakit ödeme borç takibi"""
        # Ana layout
        main_layout = QVBoxLayout()
        tab.setLayout(main_layout)
        
        # Başlık
        baslik = QLabel("💰 FİNANS - NAKİT BORÇ TAKİBİ")
        baslik.setAccessibleDescription("""
            font-size: 16pt;
            font-weight: bold;
            color: #0d47a1;
            padding: 15px;
            background-color: #bbdefb;
            border-radius: 5px;
        """)
        baslik.setAlignment(Qt.AlignCenter)
        main_layout.addWidget(baslik)
        
        # Bilgi etiketi
        info_label = QLabel("Ödeme şekli 'Nakit' olan poliçeler aşağıda listelenir. "
                           "Çift tıklayarak borç durumunu güncelleyebilirsiniz.")
        info_label.setAccessibleDescription("""
            font-size: 10pt;
            color: #37474f;
            padding: 10px;
            background-color: #fff9c4;
            border-radius: 5px;
            border-left: 4px solid #fbc02d;
        """)
        info_label.setWordWrap(True)
        main_layout.addWidget(info_label)
        
        # Tablo
        self.finans_table = QTableWidget()
        self.finans_table.setColumnCount(10)
        self.finans_table.setHorizontalHeaderLabels([
            "Poliçe No", "Müşteri", "Telefon", "Tür", "Şirket",
            "Prim (TL)", "Borç (TL)", "Ödenen (TL)", "Kalan (TL)", "Tarih"
        ])
        
        # Tablo ayarları
        self.finans_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.finans_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.finans_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.finans_table.setAlternatingRowColors(True)
        self.finans_table.itemDoubleClicked.connect(self.finans_detay_ac)
        
        self.finans_table.setAccessibleDescription("""
            QTableWidget {
                background-color: white;
                gridline-color: #cfd8dc;
                border: 2px solid #78909c;
                border-radius: 5px;
                font-size: 10pt;
            }
            QTableWidget::item {
                padding: 8px;
                color: #000000;
            }
            QTableWidget::item:selected {
                background-color: #64b5f6;
                color: #000000;
                border: 2px solid #1976d2;
            }
            QTableWidget::item:hover {
                background-color: rgba(100, 181, 246, 0.3);
            }
            QHeaderView::section {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #1976d2, stop:1 #1565c0);
                color: white;
                padding: 8px;
                border: none;
                font-weight: bold;
                font-size: 10pt;
            }
        """)
        
        main_layout.addWidget(self.finans_table)
        
        # Yenile butonu
        yenile_layout = QHBoxLayout()
        yenile_btn = QPushButton("🔄 Listeyi Yenile")
        yenile_btn.clicked.connect(self.finans_listesini_yukle)
        yenile_btn.setAccessibleDescription("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #1976d2, stop:1 #1565c0);
                color: white;
                font-size: 11pt;
                font-weight: bold;
                padding: 12px;
                border-radius: 5px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #1565c0, stop:1 #0d47a1);
            }
        """)
        yenile_layout.addStretch()
        yenile_layout.addWidget(yenile_btn)
        yenile_layout.addStretch()
        main_layout.addLayout(yenile_layout)
        
        # İlk yükleme
        self.finans_listesini_yukle()
    
    def finans_listesini_yukle(self):
        """Nakit ödeme yapılan poliçeleri yükle"""
        policeler = self.db.nakit_policeleri_getir()
        
        self.finans_table.setRowCount(0)
        
        for police in policeler:
            row_position = self.finans_table.rowCount()
            self.finans_table.insertRow(row_position)
            
            # Supabase dict formatından değerleri al
            police_id = police.get('id')
            police_no = police.get('police_no', '')
            tur = police.get('sigorta_turu', '')
            sirket = police.get('sirket', '')
            prim = police.get('prim_tutari', 0)
            
            
            # Müşteri bilgilerini al (DICT FORMAT)
            musteri_id = police.get('musteri_id')
            musteriler = self.get_musteriler_cached()
            musteri_adi = ""
            telefon = ""
            for m in musteriler:
                if m.get('id') == musteri_id:
                    musteri_adi = m.get('ad_soyad', '')
                    telefon = m.get('telefon', '')
                    break
            
            # Finans bilgileri (veritabanından çek)
            borc = prim
            odenen = police.get('odenen_tutar', 0) or 0
            kalan = borc - odenen
            
            # Poliçe ID'sini sakla (gizli kolon olarak)
            id_item = QTableWidgetItem(str(police_id))
            id_item.setData(Qt.UserRole, police_id)
            
            # Tabloya ekle
            self.finans_table.setItem(row_position, 0, QTableWidgetItem(police_no))
            self.finans_table.setItem(row_position, 1, QTableWidgetItem(musteri_adi or ""))
            self.finans_table.setItem(row_position, 2, QTableWidgetItem(telefon or ""))
            self.finans_table.setItem(row_position, 3, QTableWidgetItem(tur))
            self.finans_table.setItem(row_position, 4, QTableWidgetItem(sirket))
            self.finans_table.setItem(row_position, 5, QTableWidgetItem(f"{prim:,.2f}"))
            self.finans_table.setItem(row_position, 6, QTableWidgetItem(f"{borc:,.2f}"))
            self.finans_table.setItem(row_position, 7, QTableWidgetItem(f"{odenen:,.2f}"))
            
            # Kalan borç
            kalan_item = QTableWidgetItem(f"{kalan:,.2f}")
            if kalan > 0:
                kalan_item.setBackground(QColor("#ffcdd2"))  # Açık kırmızı
                kalan_item.setForeground(QColor("#b71c1c"))  # Koyu kırmızı
            else:
                kalan_item.setBackground(QColor("#c8e6c9"))  # Açık yeşil
                kalan_item.setForeground(QColor("#2e7d32"))  # Koyu yeşil
            self.finans_table.setItem(row_position, 8, kalan_item)
            
            # Tarih (kayit_tarihi)
            tarih = police.get('kayit_tarihi', '')
            try:
                tarih_obj = datetime.strptime(tarih.split('.')[0], "%Y-%m-%d %H:%M:%S")  # Milisaniyeleri at
                tarih_str = tarih_obj.strftime("%d.%m.%Y")
            except:
                tarih_str = tarih.split('T')[0] if 'T' in tarih else tarih  # ISO format kontrolü
            self.finans_table.setItem(row_position, 9, QTableWidgetItem(tarih_str))
            
            # Police ID'yi ilk hücrede sakla
            self.finans_table.item(row_position, 0).setData(Qt.UserRole, police_id)
    
    def finans_detay_ac(self, item):
        """Finans detay penceresini aç"""
        row = item.row()
        police_id = self.finans_table.item(row, 0).data(Qt.UserRole)
        
        dialog = FinansDetayDialog(self, police_id, self.db)
        if dialog.exec():
            # Dialog kapandığında listeyi güncelle
            self.finans_listesini_yukle()
    
    def open_ayarlar_dialog(self):
        """Ayarlar popup dialog'unu aç"""
        dialog = AyarlarDialog(self)
        dialog.exec()
    
    def on_aralik_changed(self, index):
        """Yenileme aralığı değiştiğinde"""
        araliklar = [15, 30, 60, 120, 300]  # Saniye cinsinden
        self.set_refresh_interval(araliklar[index])
    
    # ==================== PERFORMANS: CACHE YÖNETİMİ ====================
    
    def refresh_cache(self):
        """Cache'i yenile - tüm müşteri ve satışçı verilerini çek"""
        from datetime import datetime
        try:
            self._musteriler_cache = self.db.musterileri_getir()
            self._satiscilar_cache = self.db.satiscilari_getir()
            self._cache_time = datetime.now()
            print("[OK] Cache yenilendi")
        except Exception as e:
            print(f"[UYARI] Cache yenileme hatasi: {e}")
    
    def get_musteriler_cached(self):
        """Müşterileri cache'den getir"""
        from datetime import datetime
        # Cache yoksa veya süresi dolmuşsa yenile
        if self._musteriler_cache is None or self._cache_time is None:
            self.refresh_cache()
        elif (datetime.now() - self._cache_time).seconds > self._cache_timeout:
            self.refresh_cache()
        return self._musteriler_cache if self._musteriler_cache else []
    
    def get_satiscilar_cached(self):
        """Satışçıları cache'den getir"""
        from datetime import datetime
        # Cache yoksa veya süresi dolmuşsa yenile
        if self._satiscilar_cache is None or self._cache_time is None:
            self.refresh_cache()
        elif (datetime.now() - self._cache_time).seconds > self._cache_timeout:
            self.refresh_cache()
        return self._satiscilar_cache if self._satiscilar_cache else []
    
    def invalidate_cache(self):
        """Cache'i geçersiz kıl - yeni ekleme/silme/güncelleme sonrası çağrılmalı"""
        self._cache_time = None
        print("[CACHE] Gecersiz kilindi, yenilenecek...")
    
    # ==================== OTOMATIK YENİLEME ====================
    
    def setup_auto_refresh(self):
        """Otomatik yenileme timer'ını kur"""
        self.refresh_timer = QTimer(self)
        self.refresh_timer.timeout.connect(self.auto_refresh)
        
        if self.auto_refresh_enabled:
            self.refresh_timer.start(self.refresh_interval)
            print(f"[AUTO-REFRESH] Baslatildi (Her {self.refresh_interval/1000:.0f} saniye)")
            
        # Supabase Otomatik Yedekleme Timer'ı (Her 30 dakikada bir)
        self.backup_timer = QTimer(self)
        self.backup_timer.timeout.connect(self.otomatik_yedekle)
        self.backup_timer.start(30 * 60 * 1000) # 30 dakika
            
    def otomatik_yedekle(self):
        """Supabase bulutuna arka planda yedekleme yapar"""
        try:
            import supabase_backup
            supabase_backup.baslat()
        except Exception as e:
            print(f"Otomatik yedekleme başlatılamadı: {e}")
    
    def auto_refresh(self):
        """Otomatik olarak mevcut sekmeyi yenile"""
        if not self.auto_refresh_enabled:
            return
        
        # Cache'i yenile (her otomatik yenilemede) - PERFORMANS İYİLEŞTİRMESİ
        try:
            self.refresh_cache()
        except Exception as e:
            print(f"[UYARI] Cache yenileme hatasi: {e}")
        
        # Hangi sekme aktifse onu yenile
        current_tab = self.tab_widget.currentWidget()
        current_index = self.tab_widget.currentIndex()
        
        try:
            if current_index == 0:  # POLİÇE GİRİŞ
                print("[AUTO-REFRESH] Police giris sekmesi yenileniyor...")
                self.police_listesini_guncelle()
            elif current_index == 1:  # YENİLEMELER
                print("[AUTO-REFRESH] Yenilemeler yenileniyor...")
                self.yenilemeleri_yukle()
            elif current_index == 2:  # RAPORLAR
                # Rapor sayfası elle oluşturulduğu için yenilemiyoruz
                pass
            elif current_index == 3:  # FİNANS
                print("[AUTO-REFRESH] Finans yenileniyor...")
                self.finans_listesini_yukle()
            elif current_index == 4:  # AYARLAR
                # Ayarlar sekmesi yenilenmeye gerek yok
                pass
        except Exception as e:
            print(f"[UYARI] Otomatik yenileme hatasi: {e}")
    
    def toggle_auto_refresh(self, enabled):
        """Otomatik yenilemeyi aç/kapat"""
        self.auto_refresh_enabled = enabled
        
        if enabled:
            self.refresh_timer.start(self.refresh_interval)
            print(f"[AUTO-REFRESH] ACILDI (Her {self.refresh_interval/1000:.0f} saniye)")
        else:
            self.refresh_timer.stop()
            print("[AUTO-REFRESH] KAPATILDI")
    
    def set_refresh_interval(self, seconds):
        """Yenileme aralığını değiştir (saniye cinsinden)"""
        self.refresh_interval = seconds * 1000  # Milisaniyeye çevir
        
        if self.auto_refresh_enabled and self.refresh_timer.isActive():
            self.refresh_timer.stop()
    def closeEvent(self, event):
        """Uygulama kapatılırken veritabanını kapat ve timer'ı durdur"""
        if hasattr(self, 'refresh_timer'):
            self.refresh_timer.stop()
        if hasattr(self, 'backup_timer'):
            self.backup_timer.stop()
            
        # Kapanırken son bir bulut yedeği al
        try:
            import supabase_backup
            print("Kapanış yedeği alınıyor...")
            t = supabase_backup.baslat()
            t.join(3.0)  # Kapanmadan önce en fazla 3 saniye bekle
        except Exception:
            pass
            
        self.db.close()
        event.accept()


class PoliceDetayDialog(QDialog):
    """Poliçe detay ve düzenleme penceresi"""
    
    def __init__(self, parent, police_data, db):
        super().__init__(parent)
        self.parent_window = parent
        self.db = db
        self.police_data = police_data
        self.police_id = police_data.get('id')
        self.init_ui()
        self.bilgileri_yukle()
    
    def init_ui(self):
        """Pencereyi oluştur"""
        self.setWindowTitle("Poliçe Detayları")
        self.setGeometry(200, 200, 600, 700)
        self.setModal(True)
        
        layout = QVBoxLayout()
        self.setLayout(layout)
        
        # Başlık
        baslik = QLabel("📄 Poliçe Detayları ve Düzenleme")
        baslik_font = QFont("Arial", 14, QFont.Weight.Bold)
        baslik.setFont(baslik_font)
        baslik.setAlignment(Qt.AlignCenter)
        baslik.setAccessibleDescription("""
            color: white;
            padding: 15px;
            background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                       stop:0 #1976d2, stop:1 #1565c0);
            border-radius: 5px;
        """)
        layout.addWidget(baslik)
        
        # MÜŞTERİ BİLGİLERİ (Sadece görüntüleme)
        musteri_group = QGroupBox("Müşteri Bilgileri")
        musteri_layout = QFormLayout()
        musteri_group.setLayout(musteri_layout)
        
        self.musteri_ad_label = QLabel()
        self.musteri_ad_label.setAccessibleDescription("padding: 5px; background-color: #f5f5f5; border-radius: 3px;")
        musteri_layout.addRow("Ad Soyad:", self.musteri_ad_label)
        
        self.musteri_tc_label = QLabel()
        self.musteri_tc_label.setAccessibleDescription("padding: 5px; background-color: #f5f5f5; border-radius: 3px;")
        musteri_layout.addRow("TC No:", self.musteri_tc_label)
        
        self.musteri_telefon_label = QLabel()
        self.musteri_telefon_label.setAccessibleDescription("padding: 5px; background-color: #f5f5f5; border-radius: 3px;")
        musteri_layout.addRow("Telefon:", self.musteri_telefon_label)
        
        self.musteri_email_label = QLabel()
        self.musteri_email_label.setAccessibleDescription("padding: 5px; background-color: #f5f5f5; border-radius: 3px;")
        musteri_layout.addRow("E-mail:", self.musteri_email_label)
        
        layout.addWidget(musteri_group)
        
        # POLİÇE BİLGİLERİ (Düzenlenebilir)
        police_group = QGroupBox("Poliçe Bilgileri (Düzenlenebilir)")
        police_layout = QFormLayout()
        police_group.setLayout(police_layout)
        
        self.police_no_input = QLineEdit()
        police_layout.addRow("Poliçe No:", self.police_no_input)
        
        self.tur_combo = QComboBox()
        self.tur_combo.addItems([
            "Kasko", "Trafik", "YeşilKart", "İMM", "Konut", "İşyeri", 
            "Dask", "TSS", "ÖSS", "Hayat", "YTS", "FFL", "CMR", 
            "Mesleki Sorumluluk", "Nakliyat"
        ])
        police_layout.addRow("Poliçe Türü:", self.tur_combo)
        
        self.sirket_combo = QComboBox()
        self.sirket_combo.addItems([
            "Aksigorta",
            "Allianz Sigorta",
            "Anadolu Sigorta",
            "AXA Sigorta",
            "Corpus Sigorta",
            "HDI Sigorta",
            "Mapfre Sigorta",
            "Neova Sigorta",
            "Quick Sigorta",
            "Ray Sigorta",
            "Türk Nippon Sigorta",
            "Türkiye Sigorta",
            "Unico Sigorta"
        ])
        police_layout.addRow("Şirket:", self.sirket_combo)
        
        self.baslangic_date = QDateEdit()
        self.baslangic_date.setCalendarPopup(True)
        self.baslangic_date.setDisplayFormat("dd.MM.yyyy")
        police_layout.addRow("Başlangıç Tarihi:", self.baslangic_date)
        
        self.bitis_date = QDateEdit()
        self.bitis_date.setCalendarPopup(True)
        self.bitis_date.setDisplayFormat("dd.MM.yyyy")
        police_layout.addRow("Bitiş Tarihi:", self.bitis_date)
        
        self.prim_input = QLineEdit()
        police_layout.addRow("Prim Tutarı (₺):", self.prim_input)
        
        # Plaka, Belge Seri alanları
        self.plaka_input = QLineEdit()
        police_layout.addRow("Plaka:", self.plaka_input)
        
        self.belge_seri_input = QLineEdit()
        police_layout.addRow("Belge Seri:", self.belge_seri_input)
        
        self.komisyon_label = QLabel()
        self.komisyon_label.setAccessibleDescription("""
            padding: 8px; 
            background-color: #e8f5e9; 
            border-radius: 3px;
            font-weight: bold;
            color: #2e7d32;
        """)
        police_layout.addRow("Komisyon (₺):", self.komisyon_label)
        self.prim_input.textChanged.connect(self.komisyon_hesapla)
        self.tur_combo.currentTextChanged.connect(self.komisyon_hesapla)
        
        self.aciklama_input = QTextEdit()
        self.aciklama_input.setMaximumHeight(80)
        police_layout.addRow("Açıklama:", self.aciklama_input)
        
        # Satışçı
        self.satisci_combo_dialog = QComboBox()
        self.satisci_combo_dialog.addItem("Seçiniz", None)
        satiscilar = self.parent_window.get_satiscilar_cached()
        for s in satiscilar:
            self.satisci_combo_dialog.addItem(s.get('ad_soyad'), s.get('id'))
        police_layout.addRow("Satışçı:", self.satisci_combo_dialog)
        
        layout.addWidget(police_group)
        
        # BUTONLAR
        buton_layout = QHBoxLayout()
        
        # Güncelle butonu
        guncelle_btn = QPushButton("✅ GÜNCELLE")
        guncelle_btn.clicked.connect(self.guncelle)
        guncelle_btn.setAccessibleDescription("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #66bb6a, stop:1 #43a047);
                color: white;
                padding: 12px;
                font-size: 12pt;
                font-weight: bold;
                border-radius: 5px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #81c784, stop:1 #66bb6a);
            }
        """)
        buton_layout.addWidget(guncelle_btn)
        
        # Sil butonu
        sil_btn = QPushButton("🗑️ SİL")
        sil_btn.clicked.connect(self.sil)
        sil_btn.setAccessibleDescription("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #ef5350, stop:1 #e53935);
                color: white;
                padding: 12px;
                font-size: 12pt;
                font-weight: bold;
                border-radius: 5px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #e57373, stop:1 #ef5350);
            }
        """)
        buton_layout.addWidget(sil_btn)
        
        # İptal butonu
        iptal_btn = QPushButton("❌ İPTAL")
        iptal_btn.clicked.connect(self.reject)
        iptal_btn.setAccessibleDescription("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #78909c, stop:1 #546e7a);
                color: white;
                padding: 12px;
                font-size: 12pt;
                font-weight: bold;
                border-radius: 5px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #90a4ae, stop:1 #78909c);
            }
        """)
        buton_layout.addWidget(iptal_btn)
        
        layout.addLayout(buton_layout)
        
        # Stil
        self.setAccessibleDescription("""
            QDialog {
                background-color: #fafafa;
            }
            QGroupBox {
                font-weight: bold;
                border: 2px solid #78909c;
                border-radius: 8px;
                margin-top: 10px;
                padding-top: 15px;
                background-color: white;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
                color: #37474f;
            }
            QLineEdit, QComboBox, QDateEdit, QTextEdit {
                padding: 8px;
                border: 2px solid #90a4ae;
                border-radius: 4px;
                background-color: white;
                font-size: 11pt;
            }
            QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QTextEdit:focus {
                border: 2px solid #1976d2;
            }
            QLabel {
                font-size: 10pt;
            }
        """)
    
    def bilgileri_yukle(self):
        """Poliçe bilgilerini veritabanından yükle"""
        if not self.police_data:
            QMessageBox.warning(self, "Hata", "Poliçe bilgileri yüklenemedi!")
            self.reject()
            return
        
        # Müşteri bilgilerini al
        musteri_id = self.police_data.get('musteri_id')
        musteri_data = {}
        if musteri_id:
            musteriler = self.parent_window.get_musteriler_cached()
            for m in musteriler:
                if m.get('id') == musteri_id:
                    musteri_data = m
                    break
        
        # Satışçı bilgilerini al
        satisci_id = self.police_data.get('satisci_id')
        satisci_data = {}
        if satisci_id:
            satiscilar = self.parent_window.get_satiscilar_cached()
            for s in satiscilar:
                if s.get('id') == satisci_id:
                    satisci_data = s
                    break
        
        # Müşteri bilgileri
        self.musteri_ad_label.setText(musteri_data.get('ad_soyad', '-'))
        self.musteri_tc_label.setText(musteri_data.get('tc_no', '-'))
        self.musteri_telefon_label.setText(musteri_data.get('telefon', '-'))
        self.musteri_email_label.setText(musteri_data.get('email', '-'))
        
        # Poliçe bilgileri
        self.police_no_input.setText(self.police_data.get('police_no', ''))
        self.tur_combo.setCurrentText(self.police_data.get('sigorta_turu', self.police_data.get('tur', '')))
        self.sirket_combo.setCurrentText(self.police_data.get('sirket', ''))
        
        # Tarihleri ayarla
        baslangic_str = self.police_data.get('baslangic_tarihi', '')
        bitis_str = self.police_data.get('bitis_tarihi', '')
        if baslangic_str:
            baslangic = datetime.strptime(baslangic_str.split('T')[0], "%Y-%m-%d")
            self.baslangic_date.setDate(QDate(baslangic.year, baslangic.month, baslangic.day))
        if bitis_str:
            bitis = datetime.strptime(bitis_str.split('T')[0], "%Y-%m-%d")
            self.bitis_date.setDate(QDate(bitis.year, bitis.month, bitis.day))
        
        # Tutarlar
        self.prim_input.setText(str(self.police_data.get('prim_tutari', 0)))
        komisyon = self.police_data.get('komisyon', 0.0)
        self.komisyon_label.setText(f"{komisyon:,.2f} ₺")
        
        # Plaka, Belge Seri
        self.plaka_input.setText(str(self.police_data.get('plaka', '')))
        self.belge_seri_input.setText(str(self.police_data.get('belge_seri', '')))
        
        # Açıklama
        self.aciklama_input.setText(self.police_data.get('aciklama', ''))
        
        # Satışçı
        satisci_id = self.police_data.get('satisci_id')
        if satisci_id:
            for i in range(self.satisci_combo_dialog.count()):
                if self.satisci_combo_dialog.itemData(i) == satisci_id:
                    self.satisci_combo_dialog.setCurrentIndex(i)
                    break
    
    def komisyon_hesapla(self):
        """Detay ekranında komisyonu Trafik/Dask %10, diğerleri %15 olarak hesapla"""
        try:
            prim_text = self.prim_input.text().replace('.', '').replace(',', '.')
            prim = float(prim_text) if prim_text else 0.0
            sigorta_turu = self.tur_combo.currentText()
            oran = get_komisyon_orani(sigorta_turu)
            komisyon = prim * oran
            self.komisyon_label.setText(f"{komisyon:,.2f} ₺")
        except:
            self.komisyon_label.setText("0.00 ₺")
    
    def guncelle(self):
        """Poliçe bilgilerini güncelle"""
        # Değerleri al
        police_no = self.police_no_input.text().strip()
        tur = self.tur_combo.currentText()
        sirket = self.sirket_combo.currentText()
        baslangic = self.baslangic_date.date().toString("yyyy-MM-dd")
        bitis = self.bitis_date.date().toString("yyyy-MM-dd")
        
        try:
            # Türkçe format desteği: virgül ve nokta temizle
            prim_text = self.prim_input.text().replace('.', '').replace(',', '.')
            prim = float(prim_text) if prim_text else 0.0
            
            # Maksimum değer kontrolü (DECIMAL(12,2) limiti)
            if prim > 9999999999.99:
                QMessageBox.warning(self, "Uyarı", "Prim tutarı çok büyük! Maksimum: 9.999.999.999,99 TL")
                return
            
            sigorta_turu = self.tur_combo.currentText()
            if sigorta_turu == "Seçiniz":
                QMessageBox.warning(self, "Uyarı", "Lütfen sigorta türünü seçiniz!")
                return
                
            # Komisyonu otomatik hesapla
            oran = get_komisyon_orani(sigorta_turu)
            komisyon = prim * oran
        except ValueError:
            QMessageBox.warning(self, "Uyarı", "Lütfen geçerli bir prim tutarı giriniz!")
            return
        
        aciklama = self.aciklama_input.toPlainText().strip()
        plaka = self.plaka_input.text().strip()
        belge_seri = self.belge_seri_input.text().strip()
        satisci_id = self.satisci_combo_dialog.currentData()
        
        # Ödeme şekli (varsayılan)
        odeme_sekli = 'Nakit'
        
        # Validasyon
        if not police_no:
            QMessageBox.warning(self, "Uyarı", "Poliçe numarası boş olamaz!")
            return
        
        # Güncelleme yap
        success, message = self.db.police_guncelle(
            self.police_id,  # police_id (dict'ten alınan)
            police_no, tur, sirket, baslangic, bitis,
            prim, komisyon, aciklama, satisci_id, odeme_sekli,
            plaka, belge_seri, ''
        )
        
        if success:
            QMessageBox.information(self, "Başarılı", message)
            self.accept()
        else:
            QMessageBox.critical(self, "Hata", message)
    
    def sil(self):
        """Poliçeyi sil"""
        # Onay iste
        reply = QMessageBox.question(
            self, 
            "Poliçe Sil",
            f"'{self.police_data.get('police_no', '')}' numaralı poliçeyi silmek istediğinize emin misiniz?\n\nBu işlem geri alınamaz!",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            success, message = self.db.police_sil(self.police_id)
            
            if success:
                QMessageBox.information(self, "Başarılı", message)
                self.accept()
            else:
                QMessageBox.critical(self, "Hata", message)

class TarihFiltreDialog(QDialog):
    """Tarih filtresi için küçük dialog"""
    
    def __init__(self, parent, kalan_gun, gecen_gun):
        super().__init__(parent)
        self.kalan_gun = kalan_gun
        self.gecen_gun = gecen_gun
        self.init_ui()
    
    def init_ui(self):
        """Dialog'u oluştur"""
        self.setWindowTitle("Tarih Filtresi")
        self.setModal(True)
        self.setMinimumWidth(450)
        
        layout = QVBoxLayout()
        self.setLayout(layout)
        
        # Başlık
        baslik = QLabel("⚙️ Yenileme Filtresi")
        baslik.setAccessibleDescription("""
            font-size: 14pt;
            font-weight: bold;
            color: #0d47a1;
            padding: 10px;
            background-color: #bbdefb;
            border-radius: 5px;
        """)
        baslik.setAlignment(Qt.AlignCenter)
        layout.addWidget(baslik)
        
        # Form
        form_layout = QFormLayout()
        
        # Kalan gün
        kalan_widget = QWidget()
        kalan_layout = QHBoxLayout()
        kalan_widget.setLayout(kalan_layout)
        
        self.kalan_input = QLineEdit()
        self.kalan_input.setText(str(self.kalan_gun))
        self.kalan_input.setMaximumWidth(120)
        self.kalan_input.setMinimumWidth(100)
        self.kalan_input.setAlignment(Qt.AlignCenter)
        self.kalan_input.setAccessibleDescription("""
            font-size: 18pt;
            font-weight: bold;
            padding: 12px;
            border: 3px solid #1976d2;
            border-radius: 5px;
        """)
        kalan_layout.addWidget(self.kalan_input)
        kalan_layout.addWidget(QLabel("gün kalan"))
        kalan_layout.addStretch()
        
        form_layout.addRow("⏰ Kalan Gün:", kalan_widget)
        
        # Geçen gün
        gecen_widget = QWidget()
        gecen_layout = QHBoxLayout()
        gecen_widget.setLayout(gecen_layout)
        
        self.gecen_input = QLineEdit()
        self.gecen_input.setText(str(self.gecen_gun))
        self.gecen_input.setMaximumWidth(120)
        self.gecen_input.setMinimumWidth(100)
        self.gecen_input.setAlignment(Qt.AlignCenter)
        self.gecen_input.setAccessibleDescription("""
            font-size: 18pt;
            font-weight: bold;
            padding: 12px;
            border: 3px solid #e53935;
            border-radius: 5px;
        """)
        gecen_layout.addWidget(self.gecen_input)
        gecen_layout.addWidget(QLabel("gün geçen"))
        gecen_layout.addStretch()
        
        form_layout.addRow("⚠️ Geçen Gün:", gecen_widget)
        
        layout.addLayout(form_layout)
        
        # Açıklama
        aciklama = QLabel("Bitiş tarihi bu aralıktaki poliçeleri gösterir")
        aciklama.setAccessibleDescription("color: #546e7a; font-size: 9pt; padding: 10px;")
        aciklama.setAlignment(Qt.AlignCenter)
        layout.addWidget(aciklama)
        
        # Butonlar
        buton_layout = QHBoxLayout()
        
        tamam_btn = QPushButton("✅ TAMAM")
        tamam_btn.clicked.connect(self.tamam)
        tamam_btn.setAccessibleDescription("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #66bb6a, stop:1 #43a047);
                color: white;
                font-size: 11pt;
                font-weight: bold;
                padding: 10px 20px;
                border-radius: 5px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #81c784, stop:1 #66bb6a);
            }
        """)
        buton_layout.addWidget(tamam_btn)
        
        iptal_btn = QPushButton("❌ İPTAL")
        iptal_btn.clicked.connect(self.reject)
        iptal_btn.setAccessibleDescription("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #78909c, stop:1 #546e7a);
                color: white;
                font-size: 11pt;
                font-weight: bold;
                padding: 10px 20px;
                border-radius: 5px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #90a4ae, stop:1 #78909c);
            }
        """)
        buton_layout.addWidget(iptal_btn)
        
        layout.addLayout(buton_layout)
        
        # Stil
        self.setAccessibleDescription("""
            QDialog {
                background-color: #fafafa;
            }
            QLabel {
                font-size: 10pt;
            }
        """)
    
    def tamam(self):
        """Tamam butonuna basıldı"""
        try:
            self.kalan_gun = int(self.kalan_input.text())
            self.gecen_gun = int(self.gecen_input.text())
            
            if self.kalan_gun < 0 or self.gecen_gun < 0:
                QMessageBox.warning(self, "Uyarı", "Lütfen pozitif sayılar giriniz!")
                return
            
            self.accept()
        except ValueError:
            QMessageBox.warning(self, "Uyarı", "Lütfen geçerli sayılar giriniz!")


class FinansDetayDialog(QDialog):
    """Finans detay ve güncelleme penceresi"""
    def __init__(self, parent, police_id, db):
        super().__init__(parent)
        self.police_id = police_id
        self.db = db
        self.init_ui()
    
    def init_ui(self):
        """Finans detay penceresini oluştur"""
        self.setWindowTitle("💰 Finans Detayı")
        self.setModal(True)
        self.setMinimumWidth(500)
        
        layout = QVBoxLayout()
        self.setLayout(layout)
        
        # Başlık
        baslik = QLabel("BORÇ DETAYI VE GÜNCELLEME")
        baslik.setAccessibleDescription("""
            font-size: 14pt;
            font-weight: bold;
            color: #0d47a1;
            padding: 15px;
            background-color: #bbdefb;
            border-radius: 5px;
        """)
        baslik.setAlignment(Qt.AlignCenter)
        layout.addWidget(baslik)
        
        # Poliçe bilgilerini getir
        detay = self.db.finans_detay_getir(self.police_id)
        
        if not detay:
            QMessageBox.warning(self, "Hata", "Poliçe bilgileri bulunamadı!")
            self.reject()
            return
        
        police_no, musteri_adi, tur, sirket, prim, borc, odenen, kalan = detay
        
        # Eğer finans kaydı yoksa default değerler
        if borc is None:
            borc = prim
        if odenen is None:
            odenen = 0
        if kalan is None:
            kalan = borc - odenen
        
        # Bilgi grubu
        bilgi_group = QGroupBox("📋 Poliçe Bilgileri")
        bilgi_layout = QFormLayout()
        bilgi_group.setLayout(bilgi_layout)
        
        bilgi_layout.addRow("Poliçe No:", QLabel(f"<b>{police_no}</b>"))
        bilgi_layout.addRow("Müşteri:", QLabel(f"<b>{musteri_adi}</b>"))
        bilgi_layout.addRow("Tür:", QLabel(tur))
        bilgi_layout.addRow("Şirket:", QLabel(sirket))
        bilgi_layout.addRow("Prim Tutarı:", QLabel(f"<b style='color:#1976d2;'>{prim:,.2f} TL</b>"))
        
        layout.addWidget(bilgi_group)
        
        # Borç durumu
        borc_group = QGroupBox("💰 Borç Durumu")
        borc_layout = QFormLayout()
        borc_group.setLayout(borc_layout)
        
        borc_layout.addRow("Toplam Borç:", QLabel(f"<b style='font-size:12pt;'>{borc:,.2f} TL</b>"))
        borc_layout.addRow("Ödenen:", QLabel(f"<b style='color:#2e7d32; font-size:12pt;'>{odenen:,.2f} TL</b>"))
        
        kalan_renk = "#b71c1c" if kalan > 0 else "#2e7d32"
        borc_layout.addRow("Kalan Borç:", QLabel(f"<b style='color:{kalan_renk}; font-size:14pt;'>{kalan:,.2f} TL</b>"))
        
        layout.addWidget(borc_group)
        
        # Ödeme işlemi
        odeme_group = QGroupBox("💳 Ödeme İşlemi")
        odeme_layout = QVBoxLayout()
        odeme_group.setLayout(odeme_layout)
        
        # Ödeme tutarı
        odeme_form = QFormLayout()
        
        self.odeme_input = QLineEdit()
        self.odeme_input.setPlaceholderText("Ödeme tutarını giriniz...")
        self.odeme_input.textChanged.connect(self.odeme_hesapla)
        odeme_form.addRow("Ödeme Tutarı:", self.odeme_input)
        
        self.yeni_kalan_label = QLabel("-")
        self.yeni_kalan_label.setAccessibleDescription("font-size: 12pt; font-weight: bold; color: #1976d2;")
        odeme_form.addRow("Yeni Kalan:", self.yeni_kalan_label)
        
        odeme_layout.addLayout(odeme_form)
        
        # Hızlı ödeme butonları
        hizli_layout = QHBoxLayout()
        hizli_label = QLabel("Hızlı Ödeme:")
        hizli_layout.addWidget(hizli_label)
        
        tam_odemle_btn = QPushButton(f"Tamamını Öde ({kalan:,.2f} TL)")
        tam_odemle_btn.clicked.connect(lambda: self.odeme_input.setText(str(kalan)))
        tam_odemle_btn.setAccessibleDescription("""
            QPushButton {
                background-color: #2e7d32;
                color: white;
                padding: 8px;
                border-radius: 5px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #1b5e20;
            }
        """)
        hizli_layout.addWidget(tam_odemle_btn)
        
        yarim_btn = QPushButton(f"Yarısını Öde ({kalan/2:,.2f} TL)")
        yarim_btn.clicked.connect(lambda: self.odeme_input.setText(str(kalan/2)))
        yarim_btn.setAccessibleDescription("""
            QPushButton {
                background-color: #1976d2;
                color: white;
                padding: 8px;
                border-radius: 5px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #0d47a1;
            }
        """)
        hizli_layout.addWidget(yarim_btn)
        
        odeme_layout.addLayout(hizli_layout)
        
        layout.addWidget(odeme_group)
        
        # Butonlar
        buton_layout = QHBoxLayout()
        
        kaydet_btn = QPushButton("💾 KAYDET")
        kaydet_btn.clicked.connect(self.odeme_kaydet)
        kaydet_btn.setAccessibleDescription("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #2e7d32, stop:1 #1b5e20);
                color: white;
                font-size: 12pt;
                font-weight: bold;
                padding: 12px 25px;
                border-radius: 5px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #388e3c, stop:1 #2e7d32);
            }
        """)
        buton_layout.addWidget(kaydet_btn)
        
        iptal_btn = QPushButton("❌ İPTAL")
        iptal_btn.clicked.connect(self.reject)
        iptal_btn.setAccessibleDescription("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #78909c, stop:1 #546e7a);
                color: white;
                font-size: 12pt;
                font-weight: bold;
                padding: 12px 25px;
                border-radius: 5px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #90a4ae, stop:1 #78909c);
            }
        """)
        buton_layout.addWidget(iptal_btn)
        
        layout.addLayout(buton_layout)
        
        # Mevcut kalan borcu sakla
        self.mevcut_kalan = kalan
        
        # Stil
        self.setAccessibleDescription("""
            QDialog {
                background-color: #fafafa;
            }
            QGroupBox {
                font-weight: bold;
                border: 2px solid #78909c;
                border-radius: 8px;
                margin-top: 10px;
                padding-top: 15px;
                background-color: #ffffff;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
                color: #37474f;
            }
            QLineEdit {
                padding: 8px;
                border: 2px solid #90a4ae;
                border-radius: 4px;
                background-color: #fafafa;
                font-size: 11pt;
            }
            QLineEdit:focus {
                border: 2px solid #1976d2;
                background-color: #ffffff;
            }
        """)
    
    def odeme_hesapla(self):
        """Ödeme tutarına göre yeni kalan borcu hesapla"""
        try:
            odeme = float(self.odeme_input.text().replace(',', '.'))
            yeni_kalan = self.mevcut_kalan - odeme
            
            if yeni_kalan < 0:
                self.yeni_kalan_label.setText(f"<span style='color:#b71c1c;'>{yeni_kalan:,.2f} TL (Fazla ödeme!)</span>")
            elif yeni_kalan == 0:
                self.yeni_kalan_label.setText(f"<span style='color:#2e7d32;'>0.00 TL (TAM ÖDEME ✓)</span>")
            else:
                self.yeni_kalan_label.setText(f"<span style='color:#1976d2;'>{yeni_kalan:,.2f} TL</span>")
        except ValueError:
            self.yeni_kalan_label.setText("-")
    
    def odeme_kaydet(self):
        """Ödeme işlemini kaydet"""
        try:
            odeme_tutari = float(self.odeme_input.text().replace(',', '.'))
            
            if odeme_tutari <= 0:
                QMessageBox.warning(self, "Uyarı", "Lütfen geçerli bir ödeme tutarı giriniz!")
                return
            
            if odeme_tutari > self.mevcut_kalan:
                cevap = QMessageBox.question(
                    self, 
                    "Fazla Ödeme", 
                    f"Ödeme tutarı kalan borçtan fazla!\n\nKalan: {self.mevcut_kalan:,.2f} TL\n"
                    f"Ödeme: {odeme_tutari:,.2f} TL\n\nDevam etmek istiyor musunuz?",
                    QMessageBox.Yes | QMessageBox.No
                )
                if cevap == QMessageBox.No:
                    return
            
            # Veritabanını güncelle
            success, message = self.db.finans_guncelle(self.police_id, odeme_tutari)
            
            if success:
                QMessageBox.information(self, "Başarılı", message)
                self.accept()
            else:
                QMessageBox.critical(self, "Hata", message)
        
        except ValueError:
            QMessageBox.warning(self, "Uyarı", "Lütfen geçerli bir sayı giriniz!")


class LoginDialog(QDialog):
    """Kullanıcı giriş dialogu (Animasyonlu)"""
    def __init__(self, db):
        super().__init__()
        self.db = db
        self.kullanici_bilgisi = None
        self.init_ui()
    
    def init_ui(self):
        """Login penceresini oluştur"""
        self.setWindowTitle("BUDUN Sigorta - Giriş")
        # Çerçevesiz pencere, sadece logonun olduğu havalı bir açılış
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(500, 600)
        
        # Ana taşıyıcı
        self.main_widget = QWidget(self)
        self.main_widget.setGeometry(0, 0, 500, 600)
        self.main_widget.setObjectName("loginContainer")
        self.main_widget.setStyleSheet("""
            #loginContainer {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #ffffff, stop:1 #e0f2fe);
                border-radius: 20px;
                border: 1px solid #bae6fd;
            }
        """)
        
        # Logo Butonu (Ortada başlayacak)
        self.logo_btn = QPushButton("BUDUN", self.main_widget)
        self.logo_btn.setObjectName("animatedLogo")
        self.logo_btn.setGeometry(0, 250, 500, 100) # (x, y, w, h)
        self.logo_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.logo_btn.clicked.connect(self.animasyonu_baslat)
        self.logo_btn.setStyleSheet("""
            #animatedLogo {
                background: transparent;
                color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0ea5e9, stop:1 #0284c7);
                border: none;
                font-family: 'Segoe UI Black', sans-serif;
                font-size: 54pt;
                font-weight: 900;
                letter-spacing: 15px;
            }
            #animatedLogo:hover {
                color: #3b82f6;
            }
        """)
        
        # Giriş Formu (Başlangıçta gizli ve aşağıda)
        self.form_widget = QWidget(self.main_widget)
        self.form_widget.setGeometry(50, 600, 400, 300) # Ekranın altında gizli
        
        layout = QVBoxLayout(self.form_widget)
        
        # Hoşgeldiniz metni
        hosgeldin = QLabel("Hoş Geldiniz, lütfen giriş yapın.")
        hosgeldin.setAlignment(Qt.AlignCenter)
        hosgeldin.setStyleSheet("color: #64748b; font-size: 12pt; font-weight: bold; margin-bottom: 20px; background: transparent;")
        layout.addWidget(hosgeldin)
        
        self.kullanici_adi_input = QLineEdit()
        self.kullanici_adi_input.setPlaceholderText("Kullanıcı Adı")
        self.kullanici_adi_input.setFixedHeight(45)
        self.kullanici_adi_input.setStyleSheet("""
            QLineEdit {
                padding: 10px 15px;
                border: 2px solid #cbd5e1;
                border-radius: 8px;
                font-size: 12pt;
                background: #f8fafc;
            }
            QLineEdit:focus { border: 2px solid #3b82f6; background: #ffffff; }
        """)
        layout.addWidget(self.kullanici_adi_input)
        
        self.sifre_input = QLineEdit()
        self.sifre_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.sifre_input.setPlaceholderText("Şifre")
        self.sifre_input.setFixedHeight(45)
        self.sifre_input.setStyleSheet(self.kullanici_adi_input.styleSheet())
        layout.addWidget(self.sifre_input)
        
        self.hata_label = QLabel()
        self.hata_label.setStyleSheet("color: #ef4444; font-size: 10pt; font-weight: bold; background: transparent;")
        self.hata_label.setAlignment(Qt.AlignCenter)
        self.hata_label.hide()
        layout.addWidget(self.hata_label)
        
        buton_layout = QHBoxLayout()
        
        giris_btn = QPushButton("GİRİŞ YAP")
        giris_btn.setFixedHeight(50)
        giris_btn.setCursor(QCursor(Qt.PointingHandCursor))
        giris_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #3b82f6, stop:1 #2563eb);
                color: white; border: none; border-radius: 8px; font-size: 13pt; font-weight: bold;
            }
            QPushButton:hover { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #60a5fa, stop:1 #3b82f6); }
        """)
        giris_btn.clicked.connect(self.giris_yap)
        buton_layout.addWidget(giris_btn)
        
        kapat_btn = QPushButton("KAPAT")
        kapat_btn.setFixedHeight(50)
        kapat_btn.setCursor(QCursor(Qt.PointingHandCursor))
        kapat_btn.setStyleSheet("""
            QPushButton {
                background: #f1f5f9; color: #475569; border: 1px solid #cbd5e1; border-radius: 8px; font-size: 11pt; font-weight: bold;
            }
            QPushButton:hover { background: #e2e8f0; }
        """)
        kapat_btn.clicked.connect(sys.exit)
        buton_layout.addWidget(kapat_btn)
        
        layout.addLayout(buton_layout)
        
        # Enter tuşu ile giriş
        self.sifre_input.returnPressed.connect(self.giris_yap)
        self.kullanici_adi_input.returnPressed.connect(lambda: self.sifre_input.setFocus())
        
        self.animasyon_tamamlandi = False
    
    def animasyonu_baslat(self):
        if self.animasyon_tamamlandi:
            return
            
        # Logoyu yukarı kaydır
        self.logo_anim = QPropertyAnimation(self.logo_btn, b"geometry")
        self.logo_anim.setDuration(800)
        self.logo_anim.setStartValue(QRect(0, 250, 500, 100))
        self.logo_anim.setEndValue(QRect(0, 50, 500, 100))
        self.logo_anim.setEasingCurve(QEasingCurve.Type.OutBounce)
        
        # Formu aşağıdan yukarı kaydır
        self.form_anim = QPropertyAnimation(self.form_widget, b"geometry")
        self.form_anim.setDuration(800)
        self.form_anim.setStartValue(QRect(50, 600, 400, 300))
        self.form_anim.setEndValue(QRect(50, 200, 400, 300))
        self.form_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        
        self.logo_anim.start()
        self.form_anim.start()
        
        self.animasyon_tamamlandi = True
        
        # Animasyon bitince ilk inputa focus ol
        QTimer.singleShot(850, lambda: self.kullanici_adi_input.setFocus())

    def giris_yap(self):
        kullanici_adi = self.kullanici_adi_input.text().strip()
        sifre = self.sifre_input.text()
        
        if not kullanici_adi or not sifre:
            self.hata_label.setText("Lütfen kullanıcı adı ve şifre girin!")
            self.hata_label.show()
            return
        
        basarili, kullanici_bilgisi = self.db.kullanici_giris_kontrol(kullanici_adi, sifre)
        
        if basarili and kullanici_bilgisi:
            self.kullanici_bilgisi = kullanici_bilgisi
            self.accept()
        else:
            self.hata_label.setText("Kullanıcı adı veya şifre hatalı!")
            self.hata_label.show()
            self.sifre_input.clear()
            self.sifre_input.setFocus()


class AyarlarDialog(QDialog):
    """Ayarlar popup penceresi (Windows 7 Tarzı)"""
    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.init_ui()
    
    def init_ui(self):
        """Ayarlar penceresini oluştur"""
        self.setWindowTitle("BUDUN Sigorta - Ayarlar")
        self.setModal(True)
        self.setMinimumSize(800, 600)
        
        # Windows 7 tarzı arka plan
        self.setAccessibleDescription("""
            QDialog {
                background-color: #f0f0f0;
            }
            QTabWidget::pane {
                border: 1px solid #a0a0a0;
                background-color: #f0f0f0;
            }
            QTabBar::tab {
                background: #d0d0d0;
                color: #333333;
                padding: 8px 20px;
                border-top-left-radius: 4px;
                border-top-right-radius: 4px;
                margin-right: 2px;
            }
            QTabBar::tab:selected {
                background: white;
                color: #003d99;
                font-weight: bold;
            }
        """)
        
        layout = QVBoxLayout()
        self.setLayout(layout)
        
        # Tab Widget
        self.tab_widget = QTabWidget()
        layout.addWidget(self.tab_widget)
        
        # Tab 1: Ayarlar
        ayarlar_tab = QWidget()
        self.setup_ayarlar_tab(ayarlar_tab)
        self.tab_widget.addTab(ayarlar_tab, "⚙️ Ayarlar")
        
        # Tab 2: Kullanıcı Yönetimi
        kullanici_tab = QWidget()
        self.setup_kullanici_yonetimi_tab(kullanici_tab)
        self.tab_widget.addTab(kullanici_tab, "👤 Kullanıcı Yönetimi")
        
        # Komisyon oranları sekmesi kaldırıldı
        
        # Alt kısım - Kapat butonu
        alt_layout = QHBoxLayout()
        alt_layout.addStretch()
        
        kapat_btn = QPushButton("Kapat")
        kapat_btn.setFixedWidth(80)
        kapat_btn.setAccessibleDescription("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #f0f0f0, stop:1 #d0d0d0);
                color: #333333;
                border: 1px solid #8f8f8f;
                border-radius: 3px;
                padding: 6px 15px;
                font-size: 11px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #e5f3ff, stop:1 #c0e0ff);
                border: 1px solid #0078d7;
            }
            QPushButton:pressed {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #c0e0ff, stop:1 #a0d0ff);
            }
        """)
        kapat_btn.clicked.connect(self.close)
        alt_layout.addWidget(kapat_btn)
        
        layout.addLayout(alt_layout)
    
    def setup_ayarlar_tab(self, tab):
        """Ayarlar sekmesini oluştur"""
        layout = QVBoxLayout()
        tab.setLayout(layout)
        
        # İçerik Layout (Yatay - Sol, Orta, Sağ)
        content_layout = QHBoxLayout()
        
        # SOL TARAF - Otomatik Senkronizasyon
        sol_group = QGroupBox("Otomatik Senkronizasyon")
        sol_group.setAccessibleDescription("""
            QGroupBox {
                font-weight: bold;
                font-size: 11px;
                color: #333333;
                border: 1px solid #a0a0a0;
                border-radius: 0px;
                margin-top: 10px;
                padding-top: 10px;
                background-color: white;
            }
            QGroupBox::title {
                color: #003d99;
                subcontrol-origin: margin;
                left: 7px;
                padding: 0 3px;
            }
        """)
        sol_layout = QVBoxLayout()
        sol_group.setLayout(sol_layout)
        
        # Checkbox
        self.auto_refresh_checkbox = QCheckBox("Otomatik Senkronizasyonu Etkinleştir")
        self.auto_refresh_checkbox.setChecked(self.parent.auto_refresh_enabled)
        self.auto_refresh_checkbox.setAccessibleDescription("""
            QCheckBox {
                font-size: 11px;
                color: #333333;
                padding: 5px;
            }
            QCheckBox::indicator {
                width: 13px;
                height: 13px;
            }
        """)
        self.auto_refresh_checkbox.stateChanged.connect(
            lambda state: self.parent.toggle_auto_refresh(state == 2)
        )
        sol_layout.addWidget(self.auto_refresh_checkbox)
        
        # Aralık seçimi
        aralik_layout = QHBoxLayout()
        aralik_label = QLabel("Yenileme Aralığı:")
        aralik_label.setAccessibleDescription("font-size: 11px; color: #333333; padding: 5px 0;")
        aralik_layout.addWidget(aralik_label)
        
        self.aralik_combo = QComboBox()
        self.aralik_combo.addItems(["15 saniye", "30 saniye", "1 dakika", "2 dakika", "5 dakika"])
        # Mevcut aralığı seç
        araliklar = [15000, 30000, 60000, 120000, 300000]
        try:
            index = araliklar.index(self.parent.refresh_interval)
            self.aralik_combo.setCurrentIndex(index)
        except:
            self.aralik_combo.setCurrentIndex(1)
        
        self.aralik_combo.setAccessibleDescription("""
            QComboBox {
                padding: 3px 8px;
                border: 1px solid #a0a0a0;
                background-color: white;
                font-size: 11px;
            }
            QComboBox:hover {
                border: 1px solid #0078d7;
            }
        """)
        self.aralik_combo.currentIndexChanged.connect(self.on_aralik_changed)
        aralik_layout.addWidget(self.aralik_combo)
        aralik_layout.addStretch()
        sol_layout.addLayout(aralik_layout)
        
        # Durum
        self.durum_label = QLabel()
        self.update_durum_label()
        self.durum_label.setAccessibleDescription("""
            QLabel {
                padding: 8px;
                border: 1px solid #a0a0a0;
                font-size: 10px;
                margin-top: 5px;
            }
        """)
        sol_layout.addWidget(self.durum_label)
        sol_layout.addStretch()
        
        content_layout.addWidget(sol_group)
        
        # ORTA - Butonlar
        orta_layout = QVBoxLayout()
        
        # Şimdi Yenile butonu
        yenile_btn = QPushButton("Şimdi Yenile")
        yenile_btn.setAccessibleDescription("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #f0f0f0, stop:1 #d0d0d0);
                color: #333333;
                border: 1px solid #8f8f8f;
                border-radius: 3px;
                padding: 8px 15px;
                font-size: 11px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #e5f3ff, stop:1 #c0e0ff);
                border: 1px solid #0078d7;
            }
            QPushButton:pressed {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #c0e0ff, stop:1 #a0d0ff);
            }
        """)
        yenile_btn.clicked.connect(self.manuel_yenile)
        orta_layout.addWidget(yenile_btn)
        orta_layout.addStretch()
        
        content_layout.addLayout(orta_layout)
        
        # SAĞ TARAF - Veritabanı Bilgisi
        sag_group = QGroupBox("Veritabanı Bilgileri")
        sag_group.setAccessibleDescription("""
            QGroupBox {
                font-weight: bold;
                font-size: 11px;
                color: #333333;
                border: 1px solid #a0a0a0;
                border-radius: 0px;
                margin-top: 10px;
                padding-top: 10px;
                background-color: white;
            }
            QGroupBox::title {
                color: #003d99;
                subcontrol-origin: margin;
                left: 7px;
                padding: 0 3px;
            }
        """)
        sag_layout = QVBoxLayout()
        sag_group.setLayout(sag_layout)
        
        db_info = QLabel(
            "<b>Tip:</b> Supabase Cloud<br>"
            "<b>Konum:</b> İzlanda<br>"
            "<b>Güvenlik:</b> SSL<br>"
            "<b>Yedekleme:</b> Otomatik"
        )
        db_info.setAccessibleDescription("color: #333333; padding: 5px; font-size: 10px;")
        sag_layout.addWidget(db_info)
        sag_layout.addStretch()
        
        content_layout.addWidget(sag_group)
        
        layout.addLayout(content_layout)
    
    def setup_kullanici_yonetimi_tab(self, tab):
        """Kullanıcı yönetimi sekmesini oluştur"""
        layout = QVBoxLayout()
        tab.setLayout(layout)
        
        # Üst kısım - Butonlar
        ust_layout = QHBoxLayout()
        
        ekle_btn = QPushButton("➕ Yeni Kullanıcı Ekle")
        ekle_btn.setObjectName("addBtn")
        ekle_btn.clicked.connect(self.yeni_kullanici_ekle)
        ust_layout.addWidget(ekle_btn)
        
        yenile_btn = QPushButton("🔄 Yenile")
        yenile_btn.setObjectName("refreshBtn")
        yenile_btn.clicked.connect(self.kullanicilari_yukle)
        ust_layout.addWidget(yenile_btn)
        
        ust_layout.addStretch()
        layout.addLayout(ust_layout)
        
        # Kullanıcı listesi tablosu
        self.kullanici_table = QTableWidget()
        self.kullanici_table.setColumnCount(4)
        self.kullanici_table.setHorizontalHeaderLabels(["Kullanıcı Adı", "Ad Soyad", "Durum", "İşlemler"])
        self.kullanici_table.horizontalHeader().setStretchLastSection(True)
        self.kullanici_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.kullanici_table.setAccessibleDescription("""
            QTableWidget {
                border: 1px solid #a0a0a0;
                background-color: white;
                gridline-color: #d0d0d0;
                font-size: 11pt;
            }
            QTableWidget::item {
                padding: 8px;
                color: #000000;
            }
            QHeaderView::section {
                background-color: #e0e0e0;
                padding: 8px;
                border: 1px solid #a0a0a0;
                font-weight: bold;
                font-size: 11pt;
            }
        """)
        layout.addWidget(self.kullanici_table)
        
        # İlk yükleme
        self.kullanicilari_yukle()
    
    def setup_komisyon_oranlari_tab(self, tab):
        """Komisyon oranları sekmesini oluştur"""
        layout = QVBoxLayout()
        tab.setLayout(layout)
        
        # Açıklama
        aciklama = QLabel("Sigorta türlerine göre komisyon oranlarını düzenleyebilirsiniz. Oranlar yüzde (%) olarak girilmelidir.")
        aciklama.setAccessibleDescription("""
            QLabel {
                padding: 10px;
                background-color: #e3f2fd;
                border: 1px solid #90caf9;
                border-radius: 5px;
                font-size: 10pt;
                color: #0d47a1;
                margin-bottom: 10px;
            }
        """)
        aciklama.setWordWrap(True)
        layout.addWidget(aciklama)
        
        # Üst kısım - Butonlar
        ust_layout = QHBoxLayout()
        
        kaydet_btn = QPushButton("💾 Tüm Değişiklikleri Kaydet")
        kaydet_btn.setAccessibleDescription("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #4caf50, stop:1 #45a049);
                color: white;
                border: none;
                border-radius: 4px;
                padding: 8px 15px;
                font-size: 11px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #45a049, stop:1 #3d8b40);
            }
        """)
        kaydet_btn.clicked.connect(self.komisyon_oranlari_kaydet)
        ust_layout.addWidget(kaydet_btn)
        
        yenile_btn = QPushButton("🔄 Yenile")
        yenile_btn.setAccessibleDescription("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #f0f0f0, stop:1 #d0d0d0);
                color: #333333;
                border: 1px solid #8f8f8f;
                border-radius: 4px;
                padding: 8px 15px;
                font-size: 11px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #e5f3ff, stop:1 #c0e0ff);
                border: 1px solid #0078d7;
            }
        """)
        yenile_btn.clicked.connect(self.komisyon_oranlari_yukle)
        ust_layout.addWidget(yenile_btn)
        
        ust_layout.addStretch()
        layout.addLayout(ust_layout)
        
        # Komisyon oranları tablosu
        self.komisyon_table = QTableWidget()
        self.komisyon_table.setColumnCount(2)
        self.komisyon_table.setHorizontalHeaderLabels(["Sigorta Türü", "Komisyon Oranı (%)"])
        self.komisyon_table.horizontalHeader().setStretchLastSection(True)
        self.komisyon_table.setAccessibleDescription("""
            QTableWidget {
                border: 1px solid #a0a0a0;
                background-color: white;
                gridline-color: #d0d0d0;
                font-size: 11pt;
            }
            QTableWidget::item {
                padding: 8px;
                color: #000000;
            }
            QHeaderView::section {
                background-color: #e0e0e0;
                padding: 8px;
                border: 1px solid #a0a0a0;
                font-weight: bold;
                font-size: 11pt;
            }
        """)
        layout.addWidget(self.komisyon_table)
        
        # İlk yükleme
        self.komisyon_oranlari_yukle()
    
    def komisyon_oranlari_yukle(self):
        """Komisyon oranlarını yükle"""
        try:
            oranlar = self.parent.db.komisyon_oranlari_getir()
            
            # Varsayılan sigorta türleri
            varsayilan_turler = [
                "Kasko", "Trafik", "YeşilKart", "İMM", "Konut", "İşyeri", 
                "Dask", "TSS", "ÖSS", "Hayat", "YTS", "FFL", "CMR", 
                "Mesleki Sorumluluk", "Nakliyat"
            ]
            
            # Mevcut oranları dict'e çevir
            oran_dict = {}
            for oran in oranlar:
                oran_dict[oran.get('sigorta_turu')] = oran.get('komisyon_orani', 15.00)
            
            # Tüm türleri ekle (yoksa varsayılan değerle)
            toplam_satir = len(varsayilan_turler)
            self.komisyon_table.setRowCount(toplam_satir)
            
            for row, tur in enumerate(varsayilan_turler):
                # Sigorta türü (salt okunur)
                tur_item = QTableWidgetItem(tur)
                tur_item.setFlags(tur_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                tur_item.setForeground(QColor(0, 0, 0))
                self.komisyon_table.setItem(row, 0, tur_item)
                
                # Komisyon oranı (düzenlenebilir)
                oran_degeri = oran_dict.get(tur, 15.00)
                oran_item = QTableWidgetItem(f"{oran_degeri:.2f}")
                oran_item.setForeground(QColor(0, 0, 0))
                self.komisyon_table.setItem(row, 1, oran_item)
            
            # Sütun genişliklerini ayarla
            self.komisyon_table.setColumnWidth(0, 200)
            
        except Exception as e:
            QMessageBox.warning(self, "Hata", f"Komisyon oranları yüklenirken hata oluştu:\n{e}")
    
    def komisyon_oranlari_kaydet(self):
        """Komisyon oranlarını kaydet"""
        try:
            basarili = 0
            hata = 0
            
            for row in range(self.komisyon_table.rowCount()):
                tur_item = self.komisyon_table.item(row, 0)
                oran_item = self.komisyon_table.item(row, 1)
                
                if not tur_item or not oran_item:
                    continue
                
                sigorta_turu = tur_item.text()
                oran_text = oran_item.text().strip()
                
                try:
                    oran = float(oran_text)
                    if oran < 0 or oran > 100:
                        QMessageBox.warning(self, "Uyarı", f"{sigorta_turu} için geçersiz oran! (0-100 arası olmalı)")
                        hata += 1
                        continue
                    
                    # Güncelle
                    success, message = self.parent.db.komisyon_orani_guncelle(sigorta_turu, oran)
                    if success:
                        basarili += 1
                    else:
                        # Kayıt yoksa ekle
                        success, message = self.parent.db.komisyon_orani_ekle(sigorta_turu, oran)
                        if success:
                            basarili += 1
                        else:
                            hata += 1
                except ValueError:
                    QMessageBox.warning(self, "Uyarı", f"{sigorta_turu} için geçersiz oran formatı!")
                    hata += 1
            
            if basarili > 0:
                QMessageBox.information(self, "Başarılı", f"{basarili} komisyon oranı güncellendi!")
                self.komisyon_oranlari_yukle()  # Tabloyu yenile
            if hata > 0:
                QMessageBox.warning(self, "Uyarı", f"{hata} komisyon oranı güncellenemedi!")
            
        except Exception as e:
            QMessageBox.critical(self, "Hata", f"Komisyon oranları kaydedilirken hata oluştu:\n{e}")
    
    def kullanicilari_yukle(self):
        """Kullanıcı listesini yükle"""
        try:
            kullanicilar = self.parent.db.kullanicilari_getir()
            
            if not kullanicilar:
                kullanicilar = []
            
            print(f"[DEBUG] Kullanıcı sayısı: {len(kullanicilar)}")
            if kullanicilar:
                print(f"[DEBUG] İlk kullanıcı: {kullanicilar[0]}")
            
            self.kullanici_table.setRowCount(len(kullanicilar))
            
            for row, kullanici in enumerate(kullanicilar):
                # Kullanıcı Adı - None kontrolü ve string'e çevirme
                kullanici_adi_value = kullanici.get('kullanici_adi')
                if kullanici_adi_value is None:
                    kullanici_adi_value = ''
                kullanici_adi = str(kullanici_adi_value) if kullanici_adi_value else ''
                kullanici_adi_item = QTableWidgetItem(kullanici_adi)
                kullanici_adi_item.setTextAlignment(Qt.AlignCenter | Qt.AlignVCenter)
                kullanici_adi_item.setForeground(QColor(0, 0, 0))  # Siyah renk
                self.kullanici_table.setItem(row, 0, kullanici_adi_item)
                
                # Ad Soyad - None kontrolü ve string'e çevirme
                ad_soyad_value = kullanici.get('ad_soyad')
                if ad_soyad_value is None:
                    ad_soyad_value = ''
                ad_soyad = str(ad_soyad_value) if ad_soyad_value else ''
                ad_soyad_item = QTableWidgetItem(ad_soyad)
                ad_soyad_item.setTextAlignment(Qt.AlignCenter | Qt.AlignVCenter)
                ad_soyad_item.setForeground(QColor(0, 0, 0))  # Siyah renk
                self.kullanici_table.setItem(row, 1, ad_soyad_item)
                
                # Durum - None kontrolü
                durum_value = kullanici.get('durum')
                if durum_value is None:
                    durum_value = 'Aktif'
                durum = str(durum_value)
                durum_item = QTableWidgetItem(durum)
                durum_item.setTextAlignment(Qt.AlignCenter | Qt.AlignVCenter)
                if durum == 'Aktif':
                    durum_item.setForeground(QColor(0, 128, 0))
                else:
                    durum_item.setForeground(QColor(128, 0, 0))
                self.kullanici_table.setItem(row, 2, durum_item)
                
                # İşlemler butonu
                islem_widget = QWidget()
                islem_layout = QHBoxLayout()
                islem_layout.setContentsMargins(5, 2, 5, 2)
                islem_layout.setSpacing(5)
                islem_widget.setLayout(islem_layout)
                
                kullanici_id = kullanici.get('id')
                
                duzenle_btn = QPushButton("✏️ Düzenle")
                duzenle_btn.setObjectName("actionEditBtn")
                duzenle_btn.setCursor(Qt.PointingHandCursor)
                if kullanici_id:
                    duzenle_btn.clicked.connect(lambda checked, k_id=kullanici_id: self.kullanici_duzenle(k_id))
                islem_layout.addWidget(duzenle_btn)
                
                sil_btn = QPushButton("🗑️ Sil")
                sil_btn.setObjectName("actionDeleteBtn")
                sil_btn.setCursor(Qt.PointingHandCursor)
                if kullanici_id:
                    sil_btn.clicked.connect(lambda checked, k_id=kullanici_id: self.kullanici_sil(k_id))
                islem_layout.addWidget(sil_btn)
                
                self.kullanici_table.setCellWidget(row, 3, islem_widget)
        except Exception as e:
            print(f"[HATA] Kullanıcı listesi yüklenirken hata: {e}")
            import traceback
            traceback.print_exc()
        
        self.kullanici_table.resizeColumnsToContents()
        self.kullanici_table.setColumnWidth(3, 180)  # İşlemler sütunu daralmasın diye sabit bir genişlik atandı
        self.kullanici_table.resizeRowsToContents()
    
    def yeni_kullanici_ekle(self):
        """Yeni kullanıcı ekle dialogu"""
        dialog = KullaniciEkleDuzenleDialog(self, self.parent.db)
        if dialog.exec():
            self.kullanicilari_yukle()
    
    def kullanici_duzenle(self, kullanici_id):
        """Kullanıcı düzenle dialogu"""
        kullanicilar = self.parent.db.kullanicilari_getir()
        kullanici = next((k for k in kullanicilar if k.get('id') == kullanici_id), None)
        
        if kullanici:
            dialog = KullaniciEkleDuzenleDialog(self, self.parent.db, kullanici)
            if dialog.exec():
                self.kullanicilari_yukle()
    
    def kullanici_sil(self, kullanici_id):
        """Kullanıcı sil"""
        kullanicilar = self.parent.db.kullanicilari_getir()
        kullanici = next((k for k in kullanicilar if k.get('id') == kullanici_id), None)
        
        if not kullanici:
            return
        
        cevap = QMessageBox.question(
            self, 
            "Kullanıcı Sil",
            f"'{kullanici.get('kullanici_adi')}' kullanıcısını silmek istediğinize emin misiniz?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if cevap == QMessageBox.StandardButton.Yes:
            basarili, mesaj = self.parent.db.kullanici_sil(kullanici_id)
            if basarili:
                QMessageBox.information(self, "Başarılı", "Kullanıcı silindi!")
                self.kullanicilari_yukle()
            else:
                QMessageBox.warning(self, "Hata", f"Kullanıcı silinemedi: {mesaj}")
    
    def on_aralik_changed(self, index):
        """Yenileme aralığı değiştiğinde"""
        araliklar = [15, 30, 60, 120, 300]  # Saniye cinsinden
        self.parent.set_refresh_interval(araliklar[index])
        self.update_durum_label()
    
    def update_durum_label(self):
        """Durum etiketini güncelle"""
        if self.parent.auto_refresh_enabled:
            aralik = self.parent.refresh_interval / 1000
            if aralik < 60:
                aralik_str = f"{int(aralik)} saniye"
            else:
                aralik_str = f"{int(aralik/60)} dakika"
            
            self.durum_label.setText(f"Durum: AÇIK | Her {aralik_str} bir")
            self.durum_label.setAccessibleDescription(
                "QLabel { padding: 8px; border: 1px solid #a0a0a0; font-size: 10px; "
                "margin-top: 5px; background-color: #d4f1d4; color: #0d5d0d; }")
        else:
            self.durum_label.setText("Durum: KAPALI | Manuel yenileme gerekli")
            self.durum_label.setAccessibleDescription(
                "QLabel { padding: 8px; border: 1px solid #a0a0a0; font-size: 10px; "
                "margin-top: 5px; background-color: #f4d4d4; color: #8b0000; }")
    
    def manuel_yenile(self):
        """Manuel yenileme"""
        self.parent.auto_refresh()
        QMessageBox.information(self, "BUDUN Sigorta", "Veriler başarıyla yenilendi!")


class KullaniciEkleDuzenleDialog(QDialog):
    """Kullanıcı ekleme/düzenleme dialogu"""
    def __init__(self, parent, db, kullanici=None):
        super().__init__(parent)
        self.parent = parent
        self.db = db
        self.kullanici = kullanici  # None ise yeni kullanıcı, dolu ise düzenleme
        self.init_ui()
    
    def init_ui(self):
        """Dialog penceresini oluştur"""
        self.setWindowTitle("Kullanıcı Düzenle" if self.kullanici else "Yeni Kullanıcı Ekle")
        self.setModal(True)
        self.setMinimumWidth(500)
        
        self.setAccessibleDescription("""
            QDialog {
                background-color: #f0f0f0;
            }
            QLineEdit, QComboBox {
                padding: 6px;
                border: 1px solid #a0a0a0;
                border-radius: 3px;
                background-color: white;
                font-size: 10pt;
            }
            QLineEdit:focus, QComboBox:focus {
                border: 2px solid #1976d2;
            }
            QPushButton {
                padding: 8px 20px;
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #1976d2, stop:1 #1565c0);
                color: white;
                border: none;
                border-radius: 4px;
                font-size: 10pt;
                font-weight: bold;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                           stop:0 #1565c0, stop:1 #0d47a1);
            }
            QLabel {
                font-size: 10pt;
                color: #333333;
            }
            QGroupBox {
                font-weight: bold;
                border: 1px solid #a0a0a0;
                border-radius: 4px;
                margin-top: 10px;
                padding-top: 15px;
                background-color: white;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
                color: #003d99;
            }
        """)
        
        layout = QVBoxLayout()
        self.setLayout(layout)
        
        # Form Group
        form_group = QGroupBox("Kullanıcı Bilgileri")
        form_layout = QFormLayout()
        form_group.setLayout(form_layout)
        
        self.kullanici_adi_input = QLineEdit()
        self.kullanici_adi_input.setPlaceholderText("Kullanıcı adı girin")
        form_layout.addRow("Kullanıcı Adı *:", self.kullanici_adi_input)
        
        self.ad_soyad_input = QLineEdit()
        self.ad_soyad_input.setPlaceholderText("Ad soyad girin")
        form_layout.addRow("Ad Soyad *:", self.ad_soyad_input)
        
        self.sifre_input = QLineEdit()
        self.sifre_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.sifre_input.setPlaceholderText("Şifre girin" + ("" if not self.kullanici else " (değiştirmek için doldurun)"))
        form_layout.addRow("Şifre" + ("" if not self.kullanici else " (opsiyonel):"), self.sifre_input)
        
        self.durum_combo = QComboBox()
        self.durum_combo.addItems(["Aktif", "Pasif"])
        form_layout.addRow("Durum:", self.durum_combo)
        
        layout.addWidget(form_group)
        
        # Hata mesajı
        self.hata_label = QLabel()
        self.hata_label.setAccessibleDescription("color: #d32f2f; padding: 5px; font-size: 9pt;")
        self.hata_label.setAlignment(Qt.AlignCenter)
        self.hata_label.hide()
        layout.addWidget(self.hata_label)
        
        # Mevcut kullanıcı bilgilerini doldur
        if self.kullanici:
            self.kullanici_adi_input.setText(self.kullanici.get('kullanici_adi', ''))
            self.ad_soyad_input.setText(self.kullanici.get('ad_soyad', ''))
            durum_index = 0 if self.kullanici.get('durum') == 'Aktif' else 1
            self.durum_combo.setCurrentIndex(durum_index)
            self.kullanici_adi_input.setEnabled(False)  # Kullanıcı adı değiştirilemez
        
        # Butonlar
        buton_layout = QHBoxLayout()
        buton_layout.addStretch()
        
        kaydet_btn = QPushButton("Kaydet")
        kaydet_btn.setFixedWidth(100)
        kaydet_btn.clicked.connect(self.kaydet)
        buton_layout.addWidget(kaydet_btn)
        
        iptal_btn = QPushButton("İptal")
        iptal_btn.setFixedWidth(100)
        iptal_btn.clicked.connect(self.reject)
        buton_layout.addWidget(iptal_btn)
        
        layout.addLayout(buton_layout)
    
    def kaydet(self):
        """Kullanıcıyı kaydet"""
        kullanici_adi = self.kullanici_adi_input.text().strip()
        ad_soyad = self.ad_soyad_input.text().strip()
        sifre = self.sifre_input.text()
        durum = self.durum_combo.currentText()
        
        # Validasyon
        if not kullanici_adi or not ad_soyad:
            self.hata_label.setText("Lütfen kullanıcı adı ve ad soyad girin!")
            self.hata_label.show()
            return
        
        if not self.kullanici and not sifre:
            self.hata_label.setText("Yeni kullanıcı için şifre gereklidir!")
            self.hata_label.show()
            return
        
        # Kullanıcı adı kontrolü
        if not self.kullanici:  # Yeni kullanıcı
            if self.db.kullanici_adi_mevcut_mu(kullanici_adi):
                self.hata_label.setText("Bu kullanıcı adı zaten kullanılıyor!")
                self.hata_label.show()
                return
            
            # Yeni kullanıcı ekle
            basarili, mesaj = self.db.kullanici_ekle(kullanici_adi, sifre, ad_soyad, durum)
            if basarili:
                QMessageBox.information(self, "Başarılı", "Kullanıcı başarıyla eklendi!")
                self.accept()
            else:
                self.hata_label.setText(f"Hata: {mesaj}")
                self.hata_label.show()
        else:  # Düzenleme
            # Kullanıcı adı değişikliği kontrolü
            if kullanici_adi != self.kullanici.get('kullanici_adi'):
                if self.db.kullanici_adi_mevcut_mu(kullanici_adi, self.kullanici.get('id')):
                    self.hata_label.setText("Bu kullanıcı adı zaten kullanılıyor!")
                    self.hata_label.show()
                    return
            
            # Güncelleme verileri
            guncelleme_verisi = {
                'ad_soyad': ad_soyad,
                'durum': durum
            }
            
            if sifre:
                guncelleme_verisi['sifre'] = sifre
            
            if kullanici_adi != self.kullanici.get('kullanici_adi'):
                guncelleme_verisi['kullanici_adi'] = kullanici_adi
            
            # Kullanıcıyı güncelle
            basarili, mesaj = self.db.kullanici_guncelle(
                self.kullanici.get('id'),
                guncelleme_verisi.get('kullanici_adi'),
                guncelleme_verisi.get('sifre'),
                guncelleme_verisi.get('ad_soyad'),
                guncelleme_verisi.get('durum')
            )
            
            if basarili:
                QMessageBox.information(self, "Başarılı", "Kullanıcı başarıyla güncellendi!")
                self.accept()
            else:
                self.hata_label.setText(f"Hata: {mesaj}")
                self.hata_label.show()


def admin_kullanici_kontrol_ve_olustur(db):
    """Admin kullanıcısını kontrol et, yoksa oluştur"""
    kullanicilar = db.kullanicilari_getir()
    
    # Admin kullanıcısı var mı kontrol et
    admin_var = any(k.get('kullanici_adi') == 'admin' for k in kullanicilar)
    
    if not admin_var:
        # Admin kullanıcısı yok, oluştur
        basarili, mesaj = db.kullanici_ekle('admin', 'admin123', 'Yönetici', 'Aktif')
        if basarili:
            print("[OK] Admin kullanıcısı otomatik olarak oluşturuldu (kullanıcı adı: admin, şifre: admin123)")
        else:
            print(f"[UYARI] Admin kullanıcısı oluşturulamadı: {mesaj}")


def main():
    app = QApplication(sys.argv)
    
    # QSS temasını yükle
    try:
        with open("style.qss", "r", encoding="utf-8") as f:
            app.setStyleSheet(f.read())
    except Exception as e:
        print(f"Tema yüklenemedi: {e}")
        
    # Sadece yerel SQLite veritabanı bağlantısı
    try:
        db = Database()
    except Exception as e:
        print(f"Veritabanı oluşturulamadı: {e}")
        sys.exit(1)
        
    # Admin kullanıcısını kontrol et ve yoksa oluştur (her iki DB için geçerli)
    try:
        admin_kullanici_kontrol_ve_olustur(db)
    except Exception as e:
        print(f"[UYARI] Admin kullanıcı kontrolü yapılamadı: {e}")
    
    # Login dialogunu göster
    login_dialog = LoginDialog(db)
    if not login_dialog.exec():
        # Kullanıcı giriş yapmadı veya iptal etti
        sys.exit(0)
    
    # Giriş başarılı, ana pencereyi aç
    window = SigortaAcenteApp()
    window.current_user = login_dialog.kullanici_bilgisi
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()

