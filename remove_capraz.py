import sys

with open('main.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

new_lines = []
skip = False
for i, line in enumerate(lines):
    if 'def setup_capraz_satis_tab(self, tab):' in line:
        skip = True
    elif 'def open_ayarlar_dialog(self):' in line:
        skip = False
    
    if 'class CaprazSatisPoliceEkleDialog(QDialog):' in line:
        skip = True
    elif 'class FinansDetayDialog(QDialog):' in line:
        skip = False
        
    if not skip:
        # Sekme ekleme kısımlarını kaldır
        if '# Çapraz Satış Sekmesi' in line:
            continue
        if 'capraz_satis_tab = QWidget()' in line:
            continue
        if 'self.tab_widget.addTab(capraz_satis_tab, "ÇAPRAZ SATIŞ")' in line:
            continue
        if 'self.setup_capraz_satis_tab(capraz_satis_tab)' in line:
            continue
            
        # Güncelleme kısımlarını kaldır
        if "if hasattr(self, 'capraz_satis_table'):" in line:
            continue
        if "self.capraz_satis_listesini_yukle()" in line and "def " not in line:
            continue
            
        # Auto-refresh kısımlarını kaldır
        if "elif current_index == 4:  # ÇAPRAZ SATIŞ" in line:
            continue
        if "print(\"[AUTO-REFRESH] Capraz satis yenileniyor...\")" in line:
            continue
            
        # Ayarlar indexini 5'ten 4'e düşür
        if "elif current_index == 5:  # AYARLAR" in line:
            new_lines.append(line.replace("current_index == 5", "current_index == 4"))
            continue
            
        new_lines.append(line)

with open('main.py', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)

print("Çapraz satış temizlendi.")
