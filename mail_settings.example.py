# E-posta Ayarları - ÖRNEK DOSYA (Brevo API)
# Bu dosyayı mail_settings.py olarak kopyalayın ve bilgilerinizi girin
# mail_settings.py dosyası .gitignore'da olduğu için repo'ya eklenmez

import os

# Brevo API ayarları
# Brevo hesabınızdan API key alın: https://app.brevo.com/settings/keys/api
BREVO_API_KEY = os.environ.get('BREVO_API_KEY', 'your-brevo-api-key-here')

# Gönderen bilgileri
MAIL_SENDER_NAME = 'BoluCSB'
MAIL_SENDER_EMAIL = 'betonbildirim@bolucsb.com'

# Site URL (e-postalardaki linkler için)
SITE_URL = os.environ.get('SITE_URL', 'http://localhost:5000')

# ============================================================
# KURULUM TALİMATLARI:
# ============================================================
# 1. Bu dosyayı 'mail_settings.py' olarak kopyalayın
# 2. Brevo hesabı oluşturun: https://www.brevo.com/
# 3. Brevo API key alın:
#    - Brevo hesabınıza giriş yapın
#    - Settings > API Keys > Create a new API key
#    - API key'i kopyalayın ve BREVO_API_KEY'e yapıştırın
# 4. Gönderen e-posta adresini doğrulayın:
#    - Brevo > Senders & IP > Add a sender
#    - betonbildirim@bolucsb.com adresini ekleyin ve doğrulayın
# 5. SITE_URL'i production URL'inize güncelleyin (örn: https://example.com)
# ============================================================

