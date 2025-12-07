from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import pytz

db = SQLAlchemy()

# Türkiye saat dilimi
TURKEY_TZ = pytz.timezone('Europe/Istanbul')

def get_turkey_time():
    """Türkiye saatini döndür"""
    return datetime.now(TURKEY_TZ)

class User(UserMixin, db.Model):
    """Kullanıcı modeli - Admin ve Yapı Denetim kullanıcıları"""
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    company_name = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), nullable=False, default='user')  # 'admin', 'user', 'lab'
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    must_change_password = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=get_turkey_time, nullable=False)
    
    # İlişkiler
    notifications = db.relationship('Notification', backref='user', lazy='dynamic', cascade='all, delete-orphan')
    
    def set_password(self, password):
        """Şifreyi hashleyerek kaydet"""
        self.password_hash = generate_password_hash(password, method='pbkdf2:sha256')
    
    def check_password(self, password):
        """Şifre kontrolü"""
        return check_password_hash(self.password_hash, password)
    
    def is_admin(self):
        """Admin kontrolü"""
        return self.role == 'admin'
    
    def is_lab(self):
        """Laboratuvar kullanıcısı kontrolü"""
        return self.role == 'lab'
    
    def __repr__(self):
        return f'<User {self.username}>'


class Notification(db.Model):
    """Beton bildirim modeli"""
    __tablename__ = 'notifications'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    yibf_no = db.Column(db.String(100), nullable=True, index=True)
    ikn = db.Column(db.String(100), nullable=True, index=True)
    entry_type = db.Column(db.String(10), nullable=False, default='ydk')  # 'ydk' veya 'lab'
    beton_miktari = db.Column(db.String(100), nullable=False)
    kat_bolge = db.Column(db.String(200), nullable=False)
    beton_santrali_id = db.Column(db.Integer, db.ForeignKey('beton_santralleri.id'), nullable=False)
    laboratuvar_id = db.Column(db.Integer, db.ForeignKey('laboratuvarlar.id'), nullable=True)
    dokum_zamani = db.Column(db.String(5), nullable=False)  # HH:MM formatında
    dokum_tarihi = db.Column(db.Date, nullable=False, index=True)
    aciklama = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=get_turkey_time, nullable=False)
    updated_at = db.Column(db.DateTime, default=get_turkey_time, onupdate=get_turkey_time, nullable=False)
    
    def __repr__(self):
        identifier = self.yibf_no or self.ikn or 'N/A'
        return f'<Notification {identifier} - {self.dokum_tarihi}>'


class Laboratuvar(db.Model):
    """Laboratuvar modeli"""
    __tablename__ = 'laboratuvarlar'
    
    id = db.Column(db.Integer, primary_key=True)
    ad = db.Column(db.String(200), unique=True, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=get_turkey_time, nullable=False)
    
    # İlişkiler
    notifications = db.relationship('Notification', backref='laboratuvar', lazy='dynamic')
    
    def __repr__(self):
        return f'<Laboratuvar {self.ad}>'


class BetonSantrali(db.Model):
    """Beton santrali modeli"""
    __tablename__ = 'beton_santralleri'
    
    id = db.Column(db.Integer, primary_key=True)
    ad = db.Column(db.String(200), unique=True, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=get_turkey_time, nullable=False)
    
    # İlişkiler
    notifications = db.relationship('Notification', backref='beton_santrali', lazy='dynamic')
    
    def __repr__(self):
        return f'<BetonSantrali {self.ad}>'


# Association tables for EmailNotificationConfig filters
email_config_santral = db.Table('email_config_santral',
    db.Column('config_id', db.Integer, db.ForeignKey('email_notification_configs.id'), primary_key=True),
    db.Column('santral_id', db.Integer, db.ForeignKey('beton_santralleri.id'), primary_key=True)
)

email_config_yapi_denetim = db.Table('email_config_yapi_denetim',
    db.Column('config_id', db.Integer, db.ForeignKey('email_notification_configs.id'), primary_key=True),
    db.Column('user_id', db.Integer, db.ForeignKey('users.id'), primary_key=True)
)

email_config_laboratuvar = db.Table('email_config_laboratuvar',
    db.Column('config_id', db.Integer, db.ForeignKey('email_notification_configs.id'), primary_key=True),
    db.Column('laboratuvar_id', db.Integer, db.ForeignKey('laboratuvarlar.id'), primary_key=True)
)


class EmailNotificationConfig(db.Model):
    """Günlük e-posta bildirim ayarları"""
    __tablename__ = 'email_notification_configs'
    
    id = db.Column(db.Integer, primary_key=True)
    notification_date = db.Column(db.Date, nullable=False, unique=True, index=True)
    is_active = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=get_turkey_time, nullable=False)
    
    # Filtreleme ilişkileri (many-to-many)
    filtered_santraller = db.relationship('BetonSantrali', secondary=email_config_santral, lazy='dynamic', backref='email_configs')
    filtered_yapi_denetimler = db.relationship('User', secondary=email_config_yapi_denetim, lazy='dynamic', backref='email_configs')
    filtered_laboratuvarlar = db.relationship('Laboratuvar', secondary=email_config_laboratuvar, lazy='dynamic', backref='email_configs')
    
    def has_filters(self):
        """Filtreleme ayarlanmış mı kontrol et"""
        return (self.filtered_santraller.count() > 0 or 
                self.filtered_yapi_denetimler.count() > 0 or 
                self.filtered_laboratuvarlar.count() > 0)
    
    def matches_notification(self, notification):
        """Bildirim filtrelerle eşleşiyor mu kontrol et"""
        # Eğer filtre yoksa, tüm bildirimler gönderilir
        if not self.has_filters():
            return True
        
        # Beton Santrali kontrolü
        if self.filtered_santraller.count() > 0:
            if not notification.beton_santrali_id or notification.beton_santrali_id not in [s.id for s in self.filtered_santraller.all()]:
                return False
        
        # Yapı Denetim kontrolü (sadece YDK kayıtları için)
        if notification.entry_type == 'ydk' and self.filtered_yapi_denetimler.count() > 0:
            if not notification.user_id or notification.user_id not in [u.id for u in self.filtered_yapi_denetimler.all()]:
                return False
        
        # Laboratuvar kontrolü
        if self.filtered_laboratuvarlar.count() > 0:
            if not notification.laboratuvar_id or notification.laboratuvar_id not in [l.id for l in self.filtered_laboratuvarlar.all()]:
                return False
        
        return True
    
    def __repr__(self):
        return f'<EmailNotificationConfig {self.notification_date} - Active: {self.is_active}>'


class EmailRecipient(db.Model):
    """E-posta alıcıları"""
    __tablename__ = 'email_recipients'
    
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), nullable=False, unique=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=get_turkey_time, nullable=False)
    
    def __repr__(self):
        return f'<EmailRecipient {self.email}>'

