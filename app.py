from flask import Flask, render_template, redirect, url_for, flash, request
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from flask_wtf.csrf import generate_csrf
from config import Config
from models import db, User, Notification, Laboratuvar, BetonSantrali, EmailNotificationConfig, EmailRecipient, get_turkey_time, TURKEY_TZ
from forms import (LoginForm, ChangePasswordForm, FirstLoginPasswordForm, 
                   YdkNotificationForm, LabNotificationForm, UserForm, LaboratuvarForm, 
                   BetonSantraliForm, ResetPasswordForm, EmailRecipientForm)
from decorators import admin_required, password_change_required, lab_required
from datetime import date, datetime, timedelta
from sqlalchemy import or_
import pytz
import os

def get_turkey_date():
    """Türkiye'deki bugünün tarihini döndür"""
    return datetime.now(TURKEY_TZ).date()

# Flask uygulaması oluştur
app = Flask(__name__)
app.config.from_object(Config)

# CSRF token'ı tüm template'lerde kullanılabilir hale getir
@app.context_processor
def inject_csrf_token():
    return dict(csrf_token=generate_csrf)

# Instance klasörünü oluştur
os.makedirs(os.path.join(app.config['BASE_DIR'], 'instance'), exist_ok=True)

# Database başlat
db.init_app(app)

# Flask-Login başlat
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Bu sayfaya erişmek için giriş yapmalısınız.'
login_manager.login_message_category = 'warning'

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


# ==================== GENEL ROUTE'LAR ====================

@app.route('/')
def index():
    """Ana sayfa - login'e yönlendir"""
    if current_user.is_authenticated:
        if current_user.is_admin():
            return redirect(url_for('admin_dashboard'))
        if current_user.is_lab():
            return redirect(url_for('lab_dashboard'))
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    """Login sayfası"""
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data).first()
        
        if user and user.check_password(form.password.data):
            if not user.is_active:
                flash('Hesabınız devre dışı bırakılmış. Lütfen yönetici ile iletişime geçin.', 'danger')
                return redirect(url_for('login'))
            
            login_user(user)
            
            if user.must_change_password:
                flash('Güvenlik nedeniyle şifrenizi değiştirmeniz gerekmektedir.', 'warning')
                return redirect(url_for('change_password'))
            
            next_page = request.args.get('next')
            if not next_page or not next_page.startswith('/'):
                if user.is_admin():
                    next_page = url_for('admin_dashboard')
                elif user.is_lab():
                    next_page = url_for('lab_dashboard')
                else:
                    next_page = url_for('dashboard')
            
            return redirect(next_page)
        else:
            flash('Geçersiz kullanıcı adı veya şifre.', 'danger')
    
    return render_template('login.html', form=form)


@app.route('/logout')
@login_required
def logout():
    """Çıkış işlemi"""
    logout_user()
    flash('Başarıyla çıkış yaptınız.', 'success')
    return redirect(url_for('login'))


@app.route('/change-password', methods=['GET', 'POST'])
@login_required
def change_password():
    """Şifre değiştirme"""
    # İlk giriş ise farklı form
    if current_user.must_change_password:
        form = FirstLoginPasswordForm()
        if form.validate_on_submit():
            current_user.set_password(form.new_password.data)
            current_user.must_change_password = False
            db.session.commit()
            flash('Şifreniz başarıyla değiştirildi.', 'success')
            return redirect(url_for('index'))
    else:
        form = ChangePasswordForm()
        if form.validate_on_submit():
            if not current_user.check_password(form.old_password.data):
                flash('Mevcut şifreniz yanlış.', 'danger')
                return redirect(url_for('change_password'))
            
            current_user.set_password(form.new_password.data)
            db.session.commit()
            flash('Şifreniz başarıyla değiştirildi.', 'success')
            return redirect(url_for('index'))
    
    return render_template('change_password.html', form=form, 
                         first_login=current_user.must_change_password)


# ==================== KULLANICI ROUTE'LARI ====================

@app.route('/dashboard')
@login_required
@password_change_required
def dashboard():
    """Kullanıcı ana sayfası - Bugünün bildirimleri"""
    if current_user.is_admin():
        return redirect(url_for('admin_dashboard'))
    if current_user.is_lab():
        return redirect(url_for('lab_dashboard'))
    
    today = get_turkey_date()
    notifications = Notification.query.filter(
        Notification.user_id == current_user.id,
        Notification.dokum_tarihi == today,
        Notification.entry_type.in_(['ydk', None])
    ).order_by(Notification.dokum_zamani).all()
    
    return render_template('user/dashboard.html', notifications=notifications, today=today)


@app.route('/notification/add', methods=['GET', 'POST'])
@login_required
@password_change_required
def add_notification():
    """Yeni bildirim ekleme (YDK)"""
    if current_user.is_admin():
        flash('Admin kullanıcıları bildirim ekleyemez.', 'warning')
        return redirect(url_for('admin_dashboard'))
    if current_user.is_lab():
        flash('Laboratuvar kullanıcıları bu formu kullanamaz.', 'warning')
        return redirect(url_for('lab_add_notification'))
    
    form = YdkNotificationForm()
    
    # Dropdown'ları doldur (sadece aktif olanlar)
    form.laboratuvar_id.choices = [(lab.id, lab.ad) for lab in 
                                     Laboratuvar.query.filter_by(is_active=True).order_by(Laboratuvar.ad).all()]
    form.beton_santrali_id.choices = [(santral.id, santral.ad) for santral in 
                                       BetonSantrali.query.filter_by(is_active=True).order_by(BetonSantrali.ad).all()]
    
    if form.validate_on_submit():
        notification = Notification(
            user_id=current_user.id,
            entry_type='ydk',
            yibf_no=form.yibf_no.data,
            beton_miktari=form.beton_miktari.data,
            kat_bolge=form.kat_bolge.data,
            beton_santrali_id=form.beton_santrali_id.data,
            laboratuvar_id=form.laboratuvar_id.data,
            dokum_tarihi=form.dokum_tarihi.data,
            dokum_zamani=form.dokum_zamani.data,
            aciklama=form.aciklama.data
        )
        db.session.add(notification)
        db.session.commit()
        
        # E-posta bildirimi gönder
        try:
            from email_service import send_notification_email
            send_notification_email(notification, 'created', app)
        except Exception as e:
            app.logger.error(f'E-posta gönderme hatası: {e}')
        
        flash('Bildirim başarıyla eklendi.', 'success')
        return redirect(url_for('dashboard'))
    
    # Bugünün tarihini default olarak ayarla
    if request.method == 'GET':
        form.dokum_tarihi.data = get_turkey_date()
    
    return render_template('user/notification_form.html', form=form, title='Yeni Bildirim')


@app.route('/notification/edit/<int:id>', methods=['GET', 'POST'])
@login_required
@password_change_required
def edit_notification(id):
    """Bildirim düzenleme"""
    notification = Notification.query.get_or_404(id)
    
    # Sadece kendi bildirimleri düzenleyebilir
    if notification.user_id != current_user.id and not current_user.is_admin():
        flash('Bu bildirimi düzenleme yetkiniz yok.', 'danger')
        return redirect(url_for('dashboard'))
    
    if notification.entry_type not in ['ydk', None] and not current_user.is_admin():
        flash('Bu bildirimi bu form üzerinden düzenleyemezsiniz.', 'danger')
        return redirect(url_for('dashboard'))
    
    form = YdkNotificationForm(obj=notification)
    
    # Dropdown'ları doldur
    form.laboratuvar_id.choices = [(lab.id, lab.ad) for lab in 
                                     Laboratuvar.query.filter_by(is_active=True).order_by(Laboratuvar.ad).all()]
    form.beton_santrali_id.choices = [(santral.id, santral.ad) for santral in 
                                       BetonSantrali.query.filter_by(is_active=True).order_by(BetonSantrali.ad).all()]
    
    if form.validate_on_submit():
        notification.yibf_no = form.yibf_no.data
        notification.beton_miktari = form.beton_miktari.data
        notification.kat_bolge = form.kat_bolge.data
        notification.beton_santrali_id = form.beton_santrali_id.data
        notification.laboratuvar_id = form.laboratuvar_id.data
        notification.dokum_tarihi = form.dokum_tarihi.data
        notification.dokum_zamani = form.dokum_zamani.data
        notification.aciklama = form.aciklama.data
        notification.entry_type = 'ydk'
        notification.updated_at = get_turkey_time()
        db.session.commit()
        
        # E-posta bildirimi gönder
        try:
            from email_service import send_notification_email
            send_notification_email(notification, 'updated', app)
        except Exception as e:
            app.logger.error(f'E-posta gönderme hatası: {e}')
        
        flash('Bildirim başarıyla güncellendi.', 'success')
        return redirect(url_for('dashboard'))
    
    return render_template('user/notification_form.html', form=form, 
                         notification=notification, title='Bildirim Düzenle')


@app.route('/notification/delete/<int:id>', methods=['POST'])
@login_required
@password_change_required
def delete_notification(id):
    """Bildirim silme"""
    notification = Notification.query.get_or_404(id)
    
    # Sadece kendi bildirimleri silebilir
    if notification.user_id != current_user.id and not current_user.is_admin():
        flash('Bu bildirimi silme yetkiniz yok.', 'danger')
        return redirect(url_for('dashboard'))
    
    db.session.delete(notification)
    db.session.commit()
    flash('Bildirim başarıyla silindi.', 'success')
    
    return redirect(request.referrer or url_for('dashboard'))


@app.route('/my-notifications')
@login_required
@password_change_required
def my_notifications():
    """Kullanıcının tüm bildirimleri"""
    if current_user.is_admin():
        return redirect(url_for('admin_dashboard'))
    if current_user.is_lab():
        return redirect(url_for('lab_my_notifications'))
    
    notifications = Notification.query.filter(
        Notification.user_id == current_user.id,
        Notification.entry_type.in_(['ydk', None])
    ).order_by(Notification.dokum_tarihi.desc(), Notification.dokum_zamani.desc()).all()
    
    return render_template('user/my_notifications.html', notifications=notifications)


# ==================== LAB ROUTE'LARI ====================

@app.route('/lab/dashboard')
@login_required
@lab_required
@password_change_required
def lab_dashboard():
    today = get_turkey_date()
    notifications = Notification.query.filter(
        Notification.user_id == current_user.id,
        Notification.entry_type == 'lab',
        Notification.dokum_tarihi == today
    ).order_by(Notification.dokum_zamani).all()
    
    return render_template('lab/dashboard.html', notifications=notifications, today=today)


@app.route('/lab/notification/add', methods=['GET', 'POST'])
@login_required
@lab_required
@password_change_required
def lab_add_notification():
    form = LabNotificationForm()
    
    form.beton_santrali_id.choices = [(santral.id, santral.ad) for santral in 
                                       BetonSantrali.query.filter_by(is_active=True).order_by(BetonSantrali.ad).all()]
    
    if form.validate_on_submit():
        lab_record = Laboratuvar.query.filter_by(ad=current_user.company_name).first()
        notification = Notification(
            user_id=current_user.id,
            entry_type='lab',
            yibf_no='',
            ikn=form.ikn.data,
            beton_miktari=form.beton_miktari.data,
            kat_bolge=form.kat_bolge.data,
            beton_santrali_id=form.beton_santrali_id.data,
            laboratuvar_id=lab_record.id if lab_record else None,
            dokum_tarihi=form.dokum_tarihi.data,
            dokum_zamani=form.dokum_zamani.data,
            aciklama=form.aciklama.data
        )
        db.session.add(notification)
        db.session.commit()
        
        # E-posta bildirimi gönder
        try:
            from email_service import send_notification_email
            send_notification_email(notification, 'created', app)
        except Exception as e:
            app.logger.error(f'E-posta gönderme hatası: {e}')
        
        flash('Bildirim başarıyla eklendi.', 'success')
        return redirect(url_for('lab_dashboard'))
    
    if request.method == 'GET':
        form.dokum_tarihi.data = get_turkey_date()
    
    return render_template('lab/notification_form.html', form=form, title='Yeni Laboratuvar Bildirimi')


@app.route('/lab/notification/edit/<int:id>', methods=['GET', 'POST'])
@login_required
@lab_required
@password_change_required
def lab_edit_notification(id):
    notification = Notification.query.get_or_404(id)
    
    if notification.user_id != current_user.id:
        flash('Bu bildirimi düzenleme yetkiniz yok.', 'danger')
        return redirect(url_for('lab_dashboard'))
    if notification.entry_type != 'lab':
        flash('Bu bildirim laboratuvar kaydı değildir.', 'danger')
        return redirect(url_for('lab_dashboard'))
    
    form = LabNotificationForm(obj=notification)
    
    form.beton_santrali_id.choices = [(santral.id, santral.ad) for santral in 
                                       BetonSantrali.query.filter_by(is_active=True).order_by(BetonSantrali.ad).all()]
    
    if form.validate_on_submit():
        lab_record = Laboratuvar.query.filter_by(ad=current_user.company_name).first()
        notification.yibf_no = notification.yibf_no or ''
        notification.ikn = form.ikn.data
        notification.beton_miktari = form.beton_miktari.data
        notification.kat_bolge = form.kat_bolge.data
        notification.beton_santrali_id = form.beton_santrali_id.data
        notification.laboratuvar_id = lab_record.id if lab_record else None
        notification.dokum_tarihi = form.dokum_tarihi.data
        notification.dokum_zamani = form.dokum_zamani.data
        notification.aciklama = form.aciklama.data
        notification.entry_type = 'lab'
        notification.updated_at = get_turkey_time()
        db.session.commit()
        
        # E-posta bildirimi gönder
        try:
            from email_service import send_notification_email
            send_notification_email(notification, 'updated', app)
        except Exception as e:
            app.logger.error(f'E-posta gönderme hatası: {e}')
        
        flash('Bildirim başarıyla güncellendi.', 'success')
        return redirect(url_for('lab_dashboard'))
    
    return render_template('lab/notification_form.html', form=form, notification=notification, title='Laboratuvar Bildirimi Düzenle')


@app.route('/lab/my-notifications')
@login_required
@lab_required
@password_change_required
def lab_my_notifications():
    notifications = Notification.query.filter(
        Notification.user_id == current_user.id,
        Notification.entry_type == 'lab'
    ).order_by(Notification.dokum_tarihi.desc(), Notification.dokum_zamani.desc()).all()
    
    return render_template('lab/my_notifications.html', notifications=notifications)


# ==================== ADMIN ROUTE'LARI ====================

@app.route('/admin/dashboard')
@login_required
@admin_required
@password_change_required
def admin_dashboard():
    """Admin ana sayfası"""
    total_users = User.query.filter_by(role='user').count()
    total_notifications = Notification.query.count()
    today_notifications = Notification.query.filter_by(dokum_tarihi=get_turkey_date()).count()
    active_labs = Laboratuvar.query.filter_by(is_active=True).count()
    active_plants = BetonSantrali.query.filter_by(is_active=True).count()
    
    return render_template('admin/dashboard.html',
                         total_users=total_users,
                         total_notifications=total_notifications,
                         today_notifications=today_notifications,
                         active_labs=active_labs,
                         active_plants=active_plants)


# ==================== KULLANICI YÖNETİMİ ====================

@app.route('/admin/users')
@login_required
@admin_required
@password_change_required
def admin_users():
    """Kullanıcı listesi"""
    users = User.query.order_by(User.role.desc(), User.company_name).all()
    return render_template('admin/users.html', users=users)


@app.route('/admin/user/add', methods=['GET', 'POST'])
@login_required
@admin_required
@password_change_required
def admin_user_add():
    """Kullanıcı ekleme"""
    form = UserForm()
    
    if form.validate_on_submit():
        # Kullanıcı adı kontrolü
        existing_user = User.query.filter_by(username=form.username.data).first()
        if existing_user:
            flash('Bu kullanıcı adı zaten kullanılıyor.', 'danger')
            return redirect(url_for('admin_user_add'))
        
        if not form.password.data:
            flash('Şifre gereklidir.', 'danger')
            return redirect(url_for('admin_user_add'))
        
        user = User(
            username=form.username.data,
            company_name=form.company_name.data,
            role=form.role.data,
            must_change_password=True
        )
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()
        flash(f'Kullanıcı "{user.username}" başarıyla eklendi.', 'success')
        return redirect(url_for('admin_users'))
    
    return render_template('admin/user_form.html', form=form, title='Yeni Kullanıcı')


@app.route('/admin/user/edit/<int:id>', methods=['GET', 'POST'])
@login_required
@admin_required
@password_change_required
def admin_user_edit(id):
    """Kullanıcı düzenleme"""
    user = User.query.get_or_404(id)
    form = UserForm(obj=user)
    
    if form.validate_on_submit():
        # Kullanıcı adı kontrolü (kendisi hariç)
        existing_user = User.query.filter(User.username == form.username.data, User.id != id).first()
        if existing_user:
            flash('Bu kullanıcı adı zaten kullanılıyor.', 'danger')
            return redirect(url_for('admin_user_edit', id=id))
        
        user.username = form.username.data
        user.company_name = form.company_name.data
        user.role = form.role.data
        
        # Şifre değişikliği varsa
        if form.password.data:
            user.set_password(form.password.data)
            user.must_change_password = True
        
        db.session.commit()
        flash(f'Kullanıcı "{user.username}" başarıyla güncellendi.', 'success')
        return redirect(url_for('admin_users'))
    
    return render_template('admin/user_form.html', form=form, user=user, title='Kullanıcı Düzenle')


@app.route('/admin/user/delete/<int:id>', methods=['POST'])
@login_required
@admin_required
@password_change_required
def admin_user_delete(id):
    """Kullanıcı silme"""
    user = User.query.get_or_404(id)
    
    # Admin kendini silemez
    if user.id == current_user.id:
        flash('Kendinizi silemezsiniz.', 'danger')
        return redirect(url_for('admin_users'))
    
    username = user.username
    db.session.delete(user)
    db.session.commit()
    flash(f'Kullanıcı "{username}" başarıyla silindi.', 'success')
    return redirect(url_for('admin_users'))


@app.route('/admin/user/toggle/<int:id>', methods=['POST'])
@login_required
@admin_required
@password_change_required
def admin_user_toggle(id):
    """Kullanıcı aktif/pasif"""
    user = User.query.get_or_404(id)
    
    # Admin kendini pasif yapamaz
    if user.id == current_user.id:
        flash('Kendi hesabınızı devre dışı bırakamazsınız.', 'danger')
        return redirect(url_for('admin_users'))
    
    user.is_active = not user.is_active
    db.session.commit()
    
    status = 'aktif' if user.is_active else 'pasif'
    flash(f'Kullanıcı "{user.username}" {status} hale getirildi.', 'success')
    return redirect(url_for('admin_users'))


@app.route('/admin/user/reset-password/<int:id>', methods=['GET', 'POST'])
@login_required
@admin_required
@password_change_required
def admin_user_reset_password(id):
    """Admin tarafından şifre sıfırlama"""
    user = User.query.get_or_404(id)
    form = ResetPasswordForm()
    
    if form.validate_on_submit():
        user.set_password(form.new_password.data)
        user.must_change_password = True
        db.session.commit()
        flash(f'Kullanıcı "{user.username}" şifresi sıfırlandı. Kullanıcı ilk girişte şifre değiştirmek zorunda kalacak.', 'success')
        return redirect(url_for('admin_users'))
    
    return render_template('admin/reset_password.html', form=form, user=user)


# ==================== LABORATUVAR YÖNETİMİ ====================

@app.route('/admin/labs')
@login_required
@admin_required
@password_change_required
def admin_labs():
    """Laboratuvar listesi"""
    labs = Laboratuvar.query.order_by(Laboratuvar.ad).all()
    return render_template('admin/labs.html', labs=labs)


@app.route('/admin/lab/add', methods=['GET', 'POST'])
@login_required
@admin_required
@password_change_required
def admin_lab_add():
    """Laboratuvar ekleme"""
    form = LaboratuvarForm()
    
    if form.validate_on_submit():
        existing_lab = Laboratuvar.query.filter_by(ad=form.ad.data).first()
        if existing_lab:
            flash('Bu laboratuvar zaten mevcut.', 'danger')
            return redirect(url_for('admin_lab_add'))
        
        lab = Laboratuvar(ad=form.ad.data)
        db.session.add(lab)
        db.session.commit()
        flash(f'Laboratuvar "{lab.ad}" başarıyla eklendi.', 'success')
        return redirect(url_for('admin_labs'))
    
    return render_template('admin/lab_form.html', form=form, title='Yeni Laboratuvar')


@app.route('/admin/lab/edit/<int:id>', methods=['GET', 'POST'])
@login_required
@admin_required
@password_change_required
def admin_lab_edit(id):
    """Laboratuvar düzenleme"""
    lab = Laboratuvar.query.get_or_404(id)
    form = LaboratuvarForm(obj=lab)
    
    if form.validate_on_submit():
        existing_lab = Laboratuvar.query.filter(Laboratuvar.ad == form.ad.data, Laboratuvar.id != id).first()
        if existing_lab:
            flash('Bu laboratuvar adı zaten kullanılıyor.', 'danger')
            return redirect(url_for('admin_lab_edit', id=id))
        
        lab.ad = form.ad.data
        db.session.commit()
        flash(f'Laboratuvar "{lab.ad}" başarıyla güncellendi.', 'success')
        return redirect(url_for('admin_labs'))
    
    return render_template('admin/lab_form.html', form=form, lab=lab, title='Laboratuvar Düzenle')


@app.route('/admin/lab/toggle/<int:id>', methods=['POST'])
@login_required
@admin_required
@password_change_required
def admin_lab_toggle(id):
    """Laboratuvar aktif/pasif"""
    lab = Laboratuvar.query.get_or_404(id)
    lab.is_active = not lab.is_active
    db.session.commit()
    
    status = 'aktif' if lab.is_active else 'pasif'
    flash(f'Laboratuvar "{lab.ad}" {status} hale getirildi.', 'success')
    return redirect(url_for('admin_labs'))


@app.route('/admin/lab/delete/<int:id>', methods=['POST'])
@login_required
@admin_required
@password_change_required
def admin_lab_delete(id):
    """Laboratuvar silme"""
    lab = Laboratuvar.query.get_or_404(id)
    
    # İlişkili bildirim var mı kontrol et
    if lab.notifications.count() > 0:
        flash(f'Bu laboratuvarla ilişkili {lab.notifications.count()} bildirim bulunmaktadır. Önce bildirimleri siliniz veya laboratuvarı pasif yapınız.', 'danger')
        return redirect(url_for('admin_labs'))
    
    lab_name = lab.ad
    db.session.delete(lab)
    db.session.commit()
    flash(f'Laboratuvar "{lab_name}" başarıyla silindi.', 'success')
    return redirect(url_for('admin_labs'))


# ==================== BETON SANTRALİ YÖNETİMİ ====================

@app.route('/admin/plants')
@login_required
@admin_required
@password_change_required
def admin_plants():
    """Beton santrali listesi"""
    plants = BetonSantrali.query.order_by(BetonSantrali.ad).all()
    return render_template('admin/plants.html', plants=plants)


@app.route('/admin/plant/add', methods=['GET', 'POST'])
@login_required
@admin_required
@password_change_required
def admin_plant_add():
    """Beton santrali ekleme"""
    form = BetonSantraliForm()
    
    if form.validate_on_submit():
        existing_plant = BetonSantrali.query.filter_by(ad=form.ad.data).first()
        if existing_plant:
            flash('Bu santral zaten mevcut.', 'danger')
            return redirect(url_for('admin_plant_add'))
        
        plant = BetonSantrali(ad=form.ad.data)
        db.session.add(plant)
        db.session.commit()
        flash(f'Beton santrali "{plant.ad}" başarıyla eklendi.', 'success')
        return redirect(url_for('admin_plants'))
    
    return render_template('admin/plant_form.html', form=form, title='Yeni Beton Santrali')


@app.route('/admin/plant/edit/<int:id>', methods=['GET', 'POST'])
@login_required
@admin_required
@password_change_required
def admin_plant_edit(id):
    """Beton santrali düzenleme"""
    plant = BetonSantrali.query.get_or_404(id)
    form = BetonSantraliForm(obj=plant)
    
    if form.validate_on_submit():
        existing_plant = BetonSantrali.query.filter(BetonSantrali.ad == form.ad.data, BetonSantrali.id != id).first()
        if existing_plant:
            flash('Bu santral adı zaten kullanılıyor.', 'danger')
            return redirect(url_for('admin_plant_edit', id=id))
        
        plant.ad = form.ad.data
        db.session.commit()
        flash(f'Beton santrali "{plant.ad}" başarıyla güncellendi.', 'success')
        return redirect(url_for('admin_plants'))
    
    return render_template('admin/plant_form.html', form=form, plant=plant, title='Beton Santrali Düzenle')


@app.route('/admin/plant/toggle/<int:id>', methods=['POST'])
@login_required
@admin_required
@password_change_required
def admin_plant_toggle(id):
    """Beton santrali aktif/pasif"""
    plant = BetonSantrali.query.get_or_404(id)
    plant.is_active = not plant.is_active
    db.session.commit()
    
    status = 'aktif' if plant.is_active else 'pasif'
    flash(f'Beton santrali "{plant.ad}" {status} hale getirildi.', 'success')
    return redirect(url_for('admin_plants'))


@app.route('/admin/plant/delete/<int:id>', methods=['POST'])
@login_required
@admin_required
@password_change_required
def admin_plant_delete(id):
    """Beton santrali silme"""
    plant = BetonSantrali.query.get_or_404(id)
    
    # İlişkili bildirim var mı kontrol et
    if plant.notifications.count() > 0:
        flash(f'Bu santral ile ilişkili {plant.notifications.count()} bildirim bulunmaktadır. Önce bildirimleri siliniz veya santrali pasif yapınız.', 'danger')
        return redirect(url_for('admin_plants'))
    
    plant_name = plant.ad
    db.session.delete(plant)
    db.session.commit()
    flash(f'Beton santrali "{plant_name}" başarıyla silindi.', 'success')
    return redirect(url_for('admin_plants'))


# ==================== BİLDİRİM GÖRÜNTÜLEME (ADMIN) ====================

@app.route('/admin/notifications')
@login_required
@admin_required
@password_change_required
def admin_notifications():
    """Tüm bildirimleri görüntüleme (filtreleme)"""
    # Filtre parametreleri
    user_id = request.args.get('user_id', type=int)
    yibf_no = request.args.get('yibf_no', '').strip()
    lab_id = request.args.get('lab_id', type=int)
    plant_id = request.args.get('plant_id', type=int)
    date_filter = request.args.get('date_filter', '')
    entry_type = request.args.get('entry_type', 'all')
    
    # Query oluştur
    query = Notification.query
    
    # Filtreler
    if user_id:
        query = query.filter_by(user_id=user_id)
    if yibf_no:
        query = query.filter(or_(
            Notification.yibf_no.ilike(f'%{yibf_no}%'),
            Notification.ikn.ilike(f'%{yibf_no}%')
        ))
    if lab_id:
        query = query.filter_by(laboratuvar_id=lab_id)
    if plant_id:
        query = query.filter_by(beton_santrali_id=plant_id)
    if date_filter == 'today':
        query = query.filter_by(dokum_tarihi=get_turkey_date())
    elif date_filter == 'tomorrow':
        tomorrow = get_turkey_date() + timedelta(days=1)
        query = query.filter_by(dokum_tarihi=tomorrow)
    if entry_type == 'ydk':
        query = query.filter(or_(Notification.entry_type == 'ydk', Notification.entry_type.is_(None)))
    elif entry_type == 'lab':
        query = query.filter(Notification.entry_type == 'lab')
    
    notifications = query.order_by(Notification.dokum_tarihi.desc(), 
                                   Notification.dokum_zamani.desc()).all()
    
    # Dropdown'lar için veriler
    users = User.query.filter(User.role.in_(['user', 'lab'])).order_by(User.company_name).all()
    labs = Laboratuvar.query.filter_by(is_active=True).order_by(Laboratuvar.ad).all()
    plants = BetonSantrali.query.filter_by(is_active=True).order_by(BetonSantrali.ad).all()
    
    return render_template('admin/all_notifications.html',
                         notifications=notifications,
                         users=users,
                         labs=labs,
                         plants=plants,
                         filters={
                             'user_id': user_id,
                             'yibf_no': yibf_no,
                             'lab_id': lab_id,
                             'plant_id': plant_id,
                             'date_filter': date_filter,
                             'entry_type': entry_type
                         })


# ==================== E-POSTA BİLDİRİM AYARLARI (ADMIN) ====================

@app.route('/admin/email-settings')
@login_required
@admin_required
@password_change_required
def admin_email_settings():
    """E-posta bildirim ayarları sayfası"""
    today = get_turkey_date()
    
    # Bugün için ayar var mı?
    config = EmailNotificationConfig.query.filter_by(notification_date=today).first()
    is_active_today = config.is_active if config else False
    
    # Filtreleme verileri
    selected_santraller = []
    selected_yapi_denetimler = []
    selected_laboratuvarlar = []
    
    if config:
        selected_santraller = [s.id for s in config.filtered_santraller.all()]
        selected_yapi_denetimler = [u.id for u in config.filtered_yapi_denetimler.all()]
        selected_laboratuvarlar = [l.id for l in config.filtered_laboratuvarlar.all()]
    
    # Dropdown verileri
    all_santraller = BetonSantrali.query.filter_by(is_active=True).order_by(BetonSantrali.ad).all()
    all_yapi_denetimler = User.query.filter_by(role='user', is_active=True).order_by(User.company_name).all()
    all_laboratuvarlar = Laboratuvar.query.filter_by(is_active=True).order_by(Laboratuvar.ad).all()
    
    # Alıcı listesi
    recipients = EmailRecipient.query.order_by(EmailRecipient.created_at.desc()).all()
    
    # Form
    form = EmailRecipientForm()
    
    return render_template('admin/email_settings.html',
                         today=today,
                         is_active_today=is_active_today,
                         recipients=recipients,
                         form=form,
                         config=config,
                         all_santraller=all_santraller,
                         all_yapi_denetimler=all_yapi_denetimler,
                         all_laboratuvarlar=all_laboratuvarlar,
                         selected_santraller=selected_santraller,
                         selected_yapi_denetimler=selected_yapi_denetimler,
                         selected_laboratuvarlar=selected_laboratuvarlar)


@app.route('/admin/email-toggle', methods=['POST'])
@login_required
@admin_required
@password_change_required
def admin_toggle_email_notification():
    """Bugün için e-posta bildirimini aktif/pasif yap"""
    today = get_turkey_date()
    
    config = EmailNotificationConfig.query.filter_by(notification_date=today).first()
    
    if config:
        # Mevcut kaydı güncelle
        config.is_active = not config.is_active
    else:
        # Yeni kayıt oluştur (aktif olarak)
        config = EmailNotificationConfig(
            notification_date=today,
            is_active=True
        )
        db.session.add(config)
    
    db.session.commit()
    
    status = 'aktif' if config.is_active else 'pasif'
    flash(f'Bugün için e-posta bildirimi {status} hale getirildi.', 'success')
    return redirect(url_for('admin_email_settings'))


@app.route('/admin/email-recipient/add', methods=['POST'])
@login_required
@admin_required
@password_change_required
def admin_add_email_recipient():
    """Yeni e-posta alıcısı ekle"""
    form = EmailRecipientForm()
    
    if form.validate_on_submit():
        # E-posta zaten var mı kontrol et
        existing = EmailRecipient.query.filter_by(email=form.email.data.lower()).first()
        if existing:
            flash('Bu e-posta adresi zaten ekli.', 'warning')
            return redirect(url_for('admin_email_settings'))
        
        recipient = EmailRecipient(
            email=form.email.data.lower(),
            is_active=True
        )
        db.session.add(recipient)
        db.session.commit()
        flash(f'E-posta adresi başarıyla eklendi: {recipient.email}', 'success')
    else:
        for field, errors in form.errors.items():
            for error in errors:
                flash(f'{error}', 'danger')
    
    return redirect(url_for('admin_email_settings'))


@app.route('/admin/email-recipient/toggle/<int:id>', methods=['POST'])
@login_required
@admin_required
@password_change_required
def admin_toggle_email_recipient(id):
    """E-posta alıcısını aktif/pasif yap"""
    recipient = EmailRecipient.query.get_or_404(id)
    recipient.is_active = not recipient.is_active
    db.session.commit()
    
    status = 'aktif' if recipient.is_active else 'pasif'
    flash(f'E-posta adresi {status} hale getirildi: {recipient.email}', 'success')
    return redirect(url_for('admin_email_settings'))


@app.route('/admin/email-recipient/delete/<int:id>', methods=['POST'])
@login_required
@admin_required
@password_change_required
def admin_delete_email_recipient(id):
    """E-posta alıcısını sil"""
    recipient = EmailRecipient.query.get_or_404(id)
    email = recipient.email
    db.session.delete(recipient)
    db.session.commit()
    flash(f'E-posta adresi silindi: {email}', 'success')
    return redirect(url_for('admin_email_settings'))


@app.route('/admin/email-test', methods=['POST'])
@login_required
@admin_required
@password_change_required
def admin_test_email():
    """Test e-postası gönder"""
    from email_service import send_test_email
    
    success, message = send_test_email(app)
    
    if success:
        flash(message, 'success')
    else:
        flash(f'Test e-postası gönderilemedi: {message}', 'danger')
    
    return redirect(url_for('admin_email_settings'))


@app.route('/admin/email-filters/save', methods=['POST'])
@login_required
@admin_required
@password_change_required
def admin_save_email_filters():
    """E-posta bildirimi filtrelerini kaydet"""
    today = get_turkey_date()
    
    # Bugün için config var mı kontrol et, yoksa oluştur
    config = EmailNotificationConfig.query.filter_by(notification_date=today).first()
    if not config:
        config = EmailNotificationConfig(
            notification_date=today,
            is_active=False
        )
        db.session.add(config)
        db.session.flush()
    
    # Filtreleri temizle
    config.filtered_santraller = []
    config.filtered_yapi_denetimler = []
    config.filtered_laboratuvarlar = []
    
    # Yeni filtreleri ekle
    santral_ids = request.form.getlist('santral_ids[]')
    if santral_ids:
        santraller = BetonSantrali.query.filter(BetonSantrali.id.in_([int(id) for id in santral_ids])).all()
        config.filtered_santraller = santraller
    
    yapi_denetim_ids = request.form.getlist('yapi_denetim_ids[]')
    if yapi_denetim_ids:
        yapi_denetimler = User.query.filter(User.id.in_([int(id) for id in yapi_denetim_ids])).all()
        config.filtered_yapi_denetimler = yapi_denetimler
    
    laboratuvar_ids = request.form.getlist('laboratuvar_ids[]')
    if laboratuvar_ids:
        laboratuvarlar = Laboratuvar.query.filter(Laboratuvar.id.in_([int(id) for id in laboratuvar_ids])).all()
        config.filtered_laboratuvarlar = laboratuvarlar
    
    db.session.commit()
    
    filter_count = len(santral_ids) + len(yapi_denetim_ids) + len(laboratuvar_ids)
    if filter_count > 0:
        flash(f'Filtreleme ayarları kaydedildi ({filter_count} filtre seçildi).', 'success')
    else:
        flash('Filtreleme temizlendi. Tüm bildirimler gönderilecek.', 'info')
    
    return redirect(url_for('admin_email_settings'))


# ==================== HATA YÖNETİMİ ====================

@app.errorhandler(404)
def not_found_error(error):
    return render_template('errors/404.html'), 404


@app.errorhandler(500)
def internal_error(error):
    db.session.rollback()
    return render_template('errors/500.html'), 500


# ==================== VERİTABANI İNİTİALİZASYON ====================

def init_db():
    """Veritabanını başlat ve seed data ekle"""
    with app.app_context():
        db.create_all()
        
        # Admin kontrolü
        admin = User.query.filter_by(username='admin').first()
        if not admin:
            print("Seed data ekleniyor...")
            
            # Admin hesabı
            admin = User(
                username='admin',
                company_name='Yönetici',
                role='admin',
                must_change_password=True
            )
            admin.set_password('Admin123!')
            db.session.add(admin)
            
            # Yapı Denetim Kuruluşları (Alfabetik sırada)
            yapi_denetimler = [
                ('aladag', 'Aladağ Yapı Denetim'),
                ('ayc', 'Ayç Yapı Denetim'),
                ('bolum', 'Bolum Yapı Denetim'),
                ('elit', 'Bolu Elit Yapı Denetim'),
                ('kar', 'Bolu Kar Yapı Denetim'),
                ('koroglu', 'Bolu Köroğlu Yapı Denetim'),
                ('teknik', 'Bolu Teknik Yapı Denetim'),
                ('etab', 'Etab Yapı Denetim'),
                ('evin', 'Evin Bolu Yapı Denetim'),
                ('kent', 'Kent Bolu Yapı Denetim'),
                ('koza', 'Koza Yapı Denetim'),
            ]
            
            for username, company_name in yapi_denetimler:
                user = User(
                    username=username,
                    company_name=company_name,
                    role='user',
                    must_change_password=True
                )
                user.set_password('Ydk123!')
                db.session.add(user)
            
            # Laboratuvar kullanıcıları
            lab_users = [
                ('gunes', 'Güneş'),
                ('kalites', 'Kalites'),
                ('yea', 'Yea'),
            ]
            
            for username, company_name in lab_users:
                lab_user = User(
                    username=username,
                    company_name=company_name,
                    role='lab',
                    must_change_password=True
                )
                lab_user.set_password('Lab123!')
                db.session.add(lab_user)
            
            # Laboratuvarlar (Alfabetik sırada)
            lab_names = ['Güneş', 'Kalites', 'Yea']
            for name in lab_names:
                lab = Laboratuvar(ad=name)
                db.session.add(lab)
            
            # Beton Santralleri (Alfabetik sırada)
            santral_names = [
                'Abant Beton',
                'Allar Nakliyat',
                'Allar Petrol',
                'Bhb Bolu Hazır Beton',
                'Bolu Bel.',
                'Güven Hazır Beton',
                'Köroğlu Beton',
                'Şenyürek Beton',
                'Yiğit Hazır Beton'
            ]
            for name in santral_names:
                plant = BetonSantrali(ad=name)
                db.session.add(plant)
            
            db.session.commit()
            print("Seed data başarıyla eklendi!")
            print("\n" + "="*60)
            print("GİRİŞ BİLGİLERİ")
            print("="*60)
            print("\nAdmin Hesabı:")
            print("  Kullanıcı Adı: admin")
            print("  Şifre: Admin123!")
            print("\nYapı Denetim Hesapları:")
            print("  Şifre (Hepsi için): Ydk123!")
            print("  Kullanıcı Adları:")
            for username, company_name in yapi_denetimler:
                print(f"    {username:10} => {company_name}")
            print("\nLaboratuvar Hesapları:")
            print("  Şifre (Hepsi için): Lab123!")
            for username, company_name in lab_users:
                print(f"    {username:10} => {company_name}")
            print("="*60)


if __name__ == '__main__':
    init_db()
    app.run(debug=True, host='0.0.0.0', port=5000)

