from datetime import datetime
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

class Subscriber(db.Model):
    """Subscriber information model"""
    __tablename__ = 'subscribers'
    
    id = db.Column(db.Integer, primary_key=True)
    phone_number = db.Column(db.String(20), nullable=False, unique=True)
    carrier = db.Column(db.String(50), nullable=False)
    email = db.Column(db.String(255))
    name = db.Column(db.String(255))
    sms_email = db.Column(db.String(255), nullable=False)  # Generated email-to-SMS address
    
    # Telegram info
    telegram_user_id = db.Column(db.String(100))  # Telegram user ID
    telegram_username = db.Column(db.String(255))  # Telegram username
    
    # Subscription info
    payment_method = db.Column(db.String(50), default='stripe')  # stripe, paypal, crypto
    stripe_customer_id = db.Column(db.String(255))
    stripe_subscription_id = db.Column(db.String(255))
    paypal_subscription_id = db.Column(db.String(255))
    paypal_billing_agreement_id = db.Column(db.String(255))
    crypto_payment_address = db.Column(db.String(255))
    crypto_transaction_hash = db.Column(db.String(255))
    subscription_status = db.Column(db.String(50), default='inactive')  # active, inactive, canceled, past_due, pending
    
    # Timestamps
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    messages = db.relationship('ScheduledMessage', backref='subscriber', lazy=True, cascade='all, delete-orphan')
    
    def __repr__(self):
        return f'<Subscriber {self.phone_number}>'
    
    def to_dict(self):
        return {
            'id': self.id,
            'phone_number': self.phone_number,
            'carrier': self.carrier,
            'email': self.email,
            'name': self.name,
            'sms_email': self.sms_email,
            'payment_method': self.payment_method,
            'subscription_status': self.subscription_status,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }

class ScheduledMessage(db.Model):
    """Scheduled messages for subscribers"""
    __tablename__ = 'scheduled_messages'
    
    id = db.Column(db.Integer, primary_key=True)
    subscriber_id = db.Column(db.Integer, db.ForeignKey('subscribers.id'), nullable=False)
    message = db.Column(db.Text, nullable=False)
    scheduled_time = db.Column(db.DateTime, nullable=False)
    sent = db.Column(db.Boolean, default=False)
    sent_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<ScheduledMessage {self.id} for subscriber {self.subscriber_id}>'

class Subscription(db.Model):
    """Subscription payment records"""
    __tablename__ = 'subscriptions'
    
    id = db.Column(db.Integer, primary_key=True)
    subscriber_id = db.Column(db.Integer, db.ForeignKey('subscribers.id'), nullable=False)
    payment_method = db.Column(db.String(50), default='stripe')  # stripe, paypal, crypto
    
    # Stripe fields
    stripe_subscription_id = db.Column(db.String(255), unique=True)
    stripe_customer_id = db.Column(db.String(255))
    
    # PayPal fields
    paypal_subscription_id = db.Column(db.String(255))
    paypal_billing_agreement_id = db.Column(db.String(255))
    
    # Crypto fields
    crypto_payment_id = db.Column(db.String(255))
    crypto_transaction_hash = db.Column(db.String(255))
    crypto_currency = db.Column(db.String(10))  # BTC, ETH, USDC, etc.
    
    status = db.Column(db.String(50))  # active, canceled, past_due, pending, etc.
    current_period_start = db.Column(db.DateTime)
    current_period_end = db.Column(db.DateTime)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        payment_id = self.stripe_subscription_id or self.paypal_subscription_id or self.crypto_payment_id
        return f'<Subscription {payment_id}>'

