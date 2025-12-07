"""
E-posta Bildirim Servisi - Brevo API
Beton bildirimleri için e-posta gönderme işlemlerini yönetir.
"""

import requests
from datetime import datetime
import logging

# Mail ayarlarını içe aktar
try:
    from mail_settings import (
        BREVO_API_KEY, MAIL_SENDER_NAME, MAIL_SENDER_EMAIL, SITE_URL
    )
except ImportError:
    # mail_settings.py yoksa varsayılan değerler
    BREVO_API_KEY = ''
    MAIL_SENDER_NAME = 'BoluCSB'
    MAIL_SENDER_EMAIL = 'betonbildirim@bolucsb.com'
    SITE_URL = 'http://localhost:5000'

# Brevo API endpoint
BREVO_API_URL = 'https://api.brevo.com/v3/smtp/email'

# Logger ayarla
logger = logging.getLogger(__name__)


def is_email_notification_active(app):
    """Bugün için e-posta bildirimi aktif mi kontrol et"""
    from models import EmailNotificationConfig, TURKEY_TZ
    
    with app.app_context():
        today = datetime.now(TURKEY_TZ).date()
        config = EmailNotificationConfig.query.filter_by(notification_date=today).first()
        return config is not None and config.is_active


def get_active_recipients(app):
    """Aktif e-posta alıcılarını getir"""
    from models import EmailRecipient
    
    with app.app_context():
        recipients = EmailRecipient.query.filter_by(is_active=True).all()
        return [r.email for r in recipients]


def create_notification_email_html(notification, action_type, app):
    """Bildirim e-postası için HTML içeriği oluştur"""
    
    # Kayıt tipi
    if notification.entry_type == 'lab':
        record_type = 'Laboratuvar'
        identifier_label = 'İKN'
        identifier_value = notification.ikn or '-'
    else:
        record_type = 'Yapı Denetim'
        identifier_label = 'YİBF No'
        identifier_value = notification.yibf_no or '-'
    
    # İşlem tipi
    if action_type == 'created':
        action_text = 'Yeni Kayıt Eklendi'
        action_color = '#28a745'  # Yeşil
        action_code = 'YK'
    else:
        action_text = 'Kayıt Güncellendi'
        action_color = '#ffc107'  # Sarı
        action_code = 'KD'
    
    # Firma adı
    company_name = notification.user.company_name if notification.user else '-'
    
    # Beton santrali
    beton_santrali = notification.beton_santrali.ad if notification.beton_santrali else '-'
    
    # Laboratuvar
    laboratuvar = notification.laboratuvar.ad if notification.laboratuvar else '-'
    
    # Yapı Denetim (sadece YDK kayıtlarında)
    yapi_denetim = company_name if notification.entry_type == 'ydk' else '-'
    
    # Tarih formatı
    dokum_tarihi = notification.dokum_tarihi.strftime('%d.%m.%Y') if notification.dokum_tarihi else '-'
    
    # Admin panel linki
    admin_url = f"{SITE_URL}/admin/notifications"
    
    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <style>
            body {{
                font-family: Arial, sans-serif;
                line-height: 1.6;
                color: #333;
                max-width: 600px;
                margin: 0 auto;
                padding: 20px;
            }}
            .header {{
                background-color: {action_color};
                color: white;
                padding: 15px 20px;
                border-radius: 5px 5px 0 0;
                text-align: center;
            }}
            .content {{
                background-color: #f9f9f9;
                padding: 20px;
                border: 1px solid #ddd;
                border-top: none;
                border-radius: 0 0 5px 5px;
            }}
            .info-table {{
                width: 100%;
                border-collapse: collapse;
                margin: 15px 0;
            }}
            .info-table th, .info-table td {{
                padding: 10px;
                text-align: left;
                border-bottom: 1px solid #ddd;
            }}
            .info-table th {{
                background-color: #f0f0f0;
                width: 40%;
            }}
            .badge {{
                display: inline-block;
                padding: 3px 8px;
                border-radius: 3px;
                font-size: 12px;
                font-weight: bold;
            }}
            .badge-ydk {{
                background-color: #007bff;
                color: white;
            }}
            .badge-lab {{
                background-color: #28a745;
                color: white;
            }}
            .btn {{
                display: inline-block;
                padding: 8px 16px;
                background-color: #007bff;
                color: #ffffff !important;
                text-decoration: none;
                border-radius: 3px;
                margin-top: 15px;
                font-size: 13px;
                font-weight: bold;
                text-shadow: none;
            }}
            .btn:hover {{
                background-color: #0056b3;
                color: #ffffff !important;
            }}
            .footer {{
                margin-top: 20px;
                padding-top: 15px;
                border-top: 1px solid #ddd;
                font-size: 12px;
                color: #666;
                text-align: center;
            }}
        </style>
    </head>
    <body>
        <div class="header">
            <h2 style="margin: 0;">{action_text}</h2>
        </div>
        <div class="content">
            <p>
                <span class="badge badge-{'lab' if notification.entry_type == 'lab' else 'ydk'}">{record_type}</span>
                kaydı {'eklendi' if action_type == 'created' else 'güncellendi'}.
            </p>
            
            <table class="info-table">
                <tr>
                    <th>Kuruluş</th>
                    <td><strong>{company_name}</strong></td>
                </tr>
                <tr>
                    <th>{identifier_label}</th>
                    <td>{identifier_value}</td>
                </tr>
                <tr>
                    <th>Döküm Tarihi</th>
                    <td>{dokum_tarihi}</td>
                </tr>
                <tr>
                    <th>Döküm Saati</th>
                    <td>{notification.dokum_zamani}</td>
                </tr>
                <tr>
                    <th>Beton Miktarı</th>
                    <td>{notification.beton_miktari}</td>
                </tr>
                <tr>
                    <th>Kat/Bölge</th>
                    <td>{notification.kat_bolge}</td>
                </tr>
                <tr>
                    <th>Beton Santrali</th>
                    <td>{beton_santrali}</td>
                </tr>
                <tr>
                    <th>Laboratuvar</th>
                    <td>{laboratuvar}</td>
                </tr>
                {f'<tr><th>Açıklama</th><td>{notification.aciklama}</td></tr>' if notification.aciklama else ''}
            </table>
            
            <div style="text-align: center;">
                <a href="{admin_url}" class="btn">Admin Panelini Aç</a>
            </div>
        </div>
        <div class="footer">
            <p>Bu e-posta Bolu CSB Beton Bildirim Sistemi tarafından otomatik olarak gönderilmiştir.</p>
            <p>Tarih: {datetime.now().strftime('%d.%m.%Y %H:%M')}</p>
        </div>
    </body>
    </html>
    """
    
    return html


def send_notification_email(notification, action_type, app):
    """
    Bildirim e-postası gönder (Brevo API)
    
    Args:
        notification: Notification model instance
        action_type: 'created' veya 'updated'
        app: Flask application instance
    
    Returns:
        bool: Başarılı ise True, değilse False
    """
    
    # E-posta bildirimi aktif mi kontrol et
    if not is_email_notification_active(app):
        logger.info("E-posta bildirimi bugün için aktif değil, gönderilmedi.")
        return False
    
    # Bugün için config'i al ve filtreleme kontrolü yap
    from models import EmailNotificationConfig, TURKEY_TZ
    with app.app_context():
        today = datetime.now(TURKEY_TZ).date()
        config = EmailNotificationConfig.query.filter_by(notification_date=today).first()
        
        if config and config.has_filters():
            if not config.matches_notification(notification):
                logger.info(f"Bildirim filtrelerle eşleşmedi, gönderilmedi. Notification ID: {notification.id}")
                return False
    
    # Alıcıları al
    recipients = get_active_recipients(app)
    if not recipients:
        logger.info("Aktif e-posta alıcısı bulunamadı, gönderilmedi.")
        return False
    
    # Brevo API key kontrol
    if not BREVO_API_KEY or BREVO_API_KEY == 'your-brevo-api-key-here':
        logger.error("Brevo API key yapılandırılmamış")
        return False
    
    try:
        # E-posta içeriği oluştur
        html_content = create_notification_email_html(notification, action_type, app)
        
        # E-posta başlığı oluştur: YK_SS:DD/KD_SS:DD + Beton Santrali + Yapı Denetim (varsa) + Laboratuvar
        action_code = 'YK' if action_type == 'created' else 'KD'
        
        # Saat bilgisini ekle (döküm zamanı)
        dokum_zamani = notification.dokum_zamani if notification.dokum_zamani else '00:00'
        action_code_with_time = f"{action_code}_{dokum_zamani}"
        
        # Beton Santrali
        beton_santrali = notification.beton_santrali.ad if notification.beton_santrali else '-'
        
        # Yapı Denetim (sadece YDK kayıtlarında)
        yapi_denetim = notification.user.company_name if notification.entry_type == 'ydk' and notification.user else ''
        
        # Laboratuvar
        laboratuvar = notification.laboratuvar.ad if notification.laboratuvar else '-'
        
        # Başlık parçalarını oluştur
        subject_parts = [action_code_with_time, beton_santrali]
        if yapi_denetim:
            subject_parts.append(yapi_denetim)
        if laboratuvar and laboratuvar != '-':
            subject_parts.append(laboratuvar)
        
        subject = ' - '.join(subject_parts)
        
        # Brevo API payload
        payload = {
            'sender': {
                'name': MAIL_SENDER_NAME,
                'email': MAIL_SENDER_EMAIL
            },
            'to': [{'email': email} for email in recipients],
            'subject': subject,
            'htmlContent': html_content
        }
        
        # Brevo API isteği
        headers = {
            'accept': 'application/json',
            'api-key': BREVO_API_KEY,
            'content-type': 'application/json'
        }
        
        response = requests.post(BREVO_API_URL, json=payload, headers=headers)
        
        if response.status_code == 201:
            logger.info(f"E-posta başarıyla gönderildi: {subject} -> {recipients}")
            return True
        else:
            logger.error(f"Brevo API hatası: {response.status_code} - {response.text}")
            return False
        
    except requests.exceptions.RequestException as e:
        logger.error(f"Brevo API bağlantı hatası: {e}")
        return False
    except Exception as e:
        logger.error(f"E-posta gönderme hatası: {e}")
        return False


def send_test_email(app, test_email=None):
    """
    Test e-postası gönder (Brevo API)
    
    Args:
        app: Flask application instance
        test_email: Opsiyonel test e-posta adresi (belirtilmezse aktif alıcılara gönderilir)
    
    Returns:
        tuple: (success: bool, message: str)
    """
    
    # Alıcıları belirle
    if test_email:
        recipients = [test_email]
    else:
        recipients = get_active_recipients(app)
        if not recipients:
            return False, "Aktif e-posta alıcısı bulunamadı"
    
    # Brevo API key kontrol
    if not BREVO_API_KEY or BREVO_API_KEY == 'your-brevo-api-key-here':
        return False, "Brevo API key yapılandırılmamış"
    
    try:
        # Test e-postası içeriği
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
        </head>
        <body style="font-family: Arial, sans-serif; padding: 20px;">
            <h2 style="color: #28a745;">✅ Test E-postası Başarılı!</h2>
            <p>Bu bir test e-postasıdır. E-posta bildirim sistemi düzgün çalışıyor.</p>
            <p>Tarih: {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}</p>
            <hr>
            <p style="color: #666; font-size: 12px;">Bolu CSB Beton Bildirim Sistemi</p>
        </body>
        </html>
        """
        
        # Brevo API payload
        payload = {
            'sender': {
                'name': MAIL_SENDER_NAME,
                'email': MAIL_SENDER_EMAIL
            },
            'to': [{'email': email} for email in recipients],
            'subject': '[TEST] Beton Bildirim Sistemi - E-posta Testi',
            'htmlContent': html_content
        }
        
        # Brevo API isteği
        headers = {
            'accept': 'application/json',
            'api-key': BREVO_API_KEY,
            'content-type': 'application/json'
        }
        
        response = requests.post(BREVO_API_URL, json=payload, headers=headers)
        
        if response.status_code == 201:
            return True, f"Test e-postası başarıyla gönderildi: {', '.join(recipients)}"
        else:
            return False, f"Brevo API hatası: {response.status_code} - {response.text}"
        
    except requests.exceptions.RequestException as e:
        return False, f"Brevo API bağlantı hatası: {str(e)}"
    except Exception as e:
        return False, f"Hata: {str(e)}"

