"""
Telegram Bot for Subscription Service
Handles user interactions through Telegram to collect subscriber information
and manage subscriptions.
"""

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ContextTypes, ConversationHandler, filters
)
from config import Config
from models import db, Subscriber
from email_sms_gateways import get_sms_email, list_available_carriers, EMAIL_SMS_GATEWAYS
from subscription_manager import create_subscription as create_stripe_subscription
from paypal_manager import create_paypal_subscription
from crypto_manager import create_crypto_checkout, create_manual_crypto_subscription, get_crypto_wallet_addresses
from sms_sender import send_sms_to_subscriber
from scheduler import schedule_message
from datetime import datetime
import logging
import asyncio
import stripe

# Enable logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Initialize Stripe
stripe.api_key = Config.STRIPE_SECRET_KEY

# Conversation states
PHONE_NUMBER, CARRIER, EMAIL, NAME, PAYMENT_METHOD, CRYPTO_CURRENCY = range(6)

# Store user data during conversation
user_data_store = {}

def get_payment_method_keyboard():
    """Get inline keyboard for payment method selection."""
    keyboard = [
        [
            InlineKeyboardButton("💳 Stripe (Card)", callback_data="payment_stripe"),
            InlineKeyboardButton("🅿️ PayPal", callback_data="payment_paypal"),
        ],
        [
            InlineKeyboardButton("₿ Crypto (Coinbase)", callback_data="payment_crypto_coinbase"),
            InlineKeyboardButton("₿ Crypto (Manual)", callback_data="payment_crypto_manual"),
        ]
    ]
    return InlineKeyboardMarkup(keyboard)

def get_carrier_keyboard():
    """Get inline keyboard for carrier selection."""
    carriers = list_available_carriers()
    keyboard = []
    row = []
    for i, carrier in enumerate(carriers[:12]):  # Limit to 12 carriers
        row.append(InlineKeyboardButton(carrier.capitalize(), callback_data=f"carrier_{carrier}"))
        if len(row) == 2:
            keyboard.append(row)
            row = []
    if row:
        keyboard.append(row)
    return InlineKeyboardMarkup(keyboard)

def get_crypto_currency_keyboard():
    """Get inline keyboard for cryptocurrency selection."""
    keyboard = [
        [
            InlineKeyboardButton("₿ Bitcoin (BTC)", callback_data="crypto_BTC"),
            InlineKeyboardButton("Ξ Ethereum (ETH)", callback_data="crypto_ETH"),
        ],
        [
            InlineKeyboardButton("💵 USDC", callback_data="crypto_USDC"),
            InlineKeyboardButton("💵 USDT", callback_data="crypto_USDT"),
        ]
    ]
    return InlineKeyboardMarkup(keyboard)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Start the conversation and ask for phone number."""
    user = update.effective_user
    
    # Check if user already has a conversation
    if user.id in user_data_store:
        # Clear previous data
        del user_data_store[user.id]
    
    welcome_message = (
        "👋 Welcome to the Subscription Service Bot!\n\n"
        "I'll help you subscribe to our SMS service for $1.60/month.\n\n"
        "Please provide your information:\n"
        "📱 **Step 1:** Send your 10-digit phone number (e.g., 1234567890)"
    )
    
    try:
        await update.message.reply_text(
            welcome_message,
            parse_mode='Markdown'
        )
    except Exception as e:
        logger.error(f"Error sending welcome message: {e}")
        # Try without markdown
        await update.message.reply_text(
            "👋 Welcome to the Subscription Service Bot!\n\n"
            "I'll help you subscribe to our SMS service for $1.60/month.\n\n"
            "Please provide your information:\n"
            "📱 Step 1: Send your 10-digit phone number (e.g., 1234567890)"
        )
    
    # Initialize user data
    user_data_store[user.id] = {
        'telegram_user_id': str(user.id),
        'telegram_username': user.username
    }
    
    return PHONE_NUMBER

async def phone_number_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle phone number input."""
    user = update.effective_user
    phone_text = update.message.text.strip()
    
    # Clean phone number (remove non-digits)
    phone_number = ''.join(filter(str.isdigit, phone_text))
    
    if len(phone_number) != 10:
        await update.message.reply_text(
            "❌ Please enter a valid 10-digit phone number (e.g., 1234567890)"
        )
        return PHONE_NUMBER
    
    # Check if subscriber already exists
    from app import app
    with app.app_context():
        existing = Subscriber.query.filter_by(phone_number=phone_number).first()
    if existing:
        await update.message.reply_text(
            f"⚠️ This phone number is already registered.\n\n"
            f"Status: {existing.subscription_status}\n"
            f"Payment Method: {existing.payment_method}\n\n"
            "Use /cancel to start over or /status to check your subscription."
        )
        return ConversationHandler.END
    
    # Store phone number
    user_data_store[user.id]['phone_number'] = phone_number
    
    # Ask for carrier
    carrier_list = "\n".join([f"• {c.capitalize()}" for c in list_available_carriers()[:10]])
    
    await update.message.reply_text(
        f"✅ Phone number received: {phone_number}\n\n"
        f"📱 **Step 2:** Select your carrier:",
        reply_markup=get_carrier_keyboard(),
        parse_mode='Markdown'
    )
    
    return CARRIER

async def carrier_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle carrier selection."""
    query = update.callback_query
    await query.answer()
    
    user = query.from_user
    carrier = query.data.replace("carrier_", "")
    
    user_data_store[user.id]['carrier'] = carrier
    
    await query.edit_message_text(
        f"✅ Carrier selected: {carrier.capitalize()}\n\n"
        f"📧 **Step 3:** Send your email address (or /skip to skip)",
        parse_mode='Markdown'
    )
    
    return EMAIL

async def email_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle email input."""
    user = update.effective_user
    email = update.message.text.strip()
    
    # Basic email validation
    if '@' not in email or '.' not in email:
        await update.message.reply_text(
            "❌ Please enter a valid email address (or /skip to skip)"
        )
        return EMAIL
    
    user_data_store[user.id]['email'] = email
    
    await update.message.reply_text(
        f"✅ Email received: {email}\n\n"
        f"👤 **Step 4:** Send your name (or /skip to skip)",
        parse_mode='Markdown'
    )
    
    return NAME

async def skip_email(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Skip email input."""
    user = update.effective_user
    user_data_store[user.id]['email'] = None
    
    await update.message.reply_text(
        "⏭️ Email skipped.\n\n"
        "👤 **Step 4:** Send your name (or /skip to skip)",
        parse_mode='Markdown'
    )
    
    return NAME

async def name_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Handle name input."""
    user = update.effective_user
    name = update.message.text.strip()
    
    user_data_store[user.id]['name'] = name
    
    await update.message.reply_text(
        f"✅ Name received: {name}\n\n"
        f"💳 **Step 5:** Select your payment method:",
        reply_markup=get_payment_method_keyboard(),
        parse_mode='Markdown'
    )
    
    return PAYMENT_METHOD

async def skip_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Skip name input."""
    user = update.effective_user
    user_data_store[user.id]['name'] = None
    
    await update.message.reply_text(
        "⏭️ Name skipped.\n\n"
        "💳 **Step 5:** Select your payment method:",
        reply_markup=get_payment_method_keyboard(),
        parse_mode='Markdown'
    )
    
    return PAYMENT_METHOD

async def payment_method_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle payment method selection."""
    query = update.callback_query
    await query.answer()
    
    user = query.from_user
    data = query.data
    
    if data.startswith("payment_"):
        payment_type = data.replace("payment_", "")
        
        if payment_type == "stripe":
            await process_subscription(user.id, "stripe", query, update)
        elif payment_type == "paypal":
            await process_subscription(user.id, "paypal", query, update)
        elif payment_type == "crypto_coinbase":
            await process_subscription(user.id, "crypto", query, update, crypto_type="coinbase")
        elif payment_type == "crypto_manual":
            await query.edit_message_text(
                "₿ **Select cryptocurrency:**",
                reply_markup=get_crypto_currency_keyboard(),
                parse_mode='Markdown'
            )
            return CRYPTO_CURRENCY
    elif data.startswith("crypto_"):
        currency = data.replace("crypto_", "")
        await process_subscription(user.id, "crypto", query, update, crypto_type="manual", currency=currency)
    
    return ConversationHandler.END

async def process_subscription(user_id, payment_method, query, update, crypto_type=None, currency=None):
    """Process subscription creation."""
    try:
        user_data = user_data_store.get(user_id)
        if not user_data:
            await query.edit_message_text("❌ Error: Session expired. Please start over with /start")
            return
        
        # Generate SMS email address
        sms_email = get_sms_email(user_data['phone_number'], user_data['carrier'])
        
        # Create subscriber with database context
        from app import app
        with app.app_context():
            subscriber = Subscriber(
                phone_number=user_data['phone_number'],
                carrier=user_data['carrier'],
                email=user_data.get('email'),
                name=user_data.get('name'),
                sms_email=sms_email,
                telegram_user_id=user_data['telegram_user_id'],
                telegram_username=user_data.get('telegram_username'),
                payment_method=payment_method,
                subscription_status='inactive'
            )
            db.session.add(subscriber)
            db.session.commit()
            
            # Get the subscriber ID for later use
            subscriber_id = subscriber.id
            
            # Create subscription based on payment method
            if payment_method == 'stripe':
                try:
                    # Create Stripe customer first (if not exists)
                    if not subscriber.stripe_customer_id:
                        from subscription_manager import create_stripe_customer
                        create_stripe_customer(subscriber)
                    
                    # Create Stripe Checkout session for payment collection
                    # This will automatically create the subscription when payment is collected
                    try:
                        checkout_session = stripe.checkout.Session.create(
                            customer=subscriber.stripe_customer_id,
                            payment_method_types=['card'],
                            line_items=[{
                                'price_data': {
                                    'currency': 'usd',
                                    'product_data': {'name': 'Monthly Subscription'},
                                    'unit_amount': int(Config.MONTHLY_PRICE * 100),
                                    'recurring': {'interval': 'month'}
                                },
                                'quantity': 1,
                            }],
                            mode='subscription',
                            success_url=f"{Config.BASE_URL}/api/subscribe/success?session_id={{CHECKOUT_SESSION_ID}}",
                            cancel_url=f"{Config.BASE_URL}/api/subscribe/cancel",
                            metadata={
                                'subscriber_id': subscriber.id,
                                'phone_number': subscriber.phone_number
                            }
                        )
                        payment_url = checkout_session.url
                        
                        # Update subscriber status to pending
                        subscriber.subscription_status = 'pending'
                        db.session.commit()
                        
                        message = (
                            f"✅ **Subscription Setup Started!**\n\n"
                            f"📱 Phone: {subscriber.phone_number}\n"
                            f"📡 Carrier: {subscriber.carrier.capitalize()}\n"
                            f"💳 Payment: Stripe\n\n"
                            f"🔗 **Complete Payment:**\n{payment_url}\n\n"
                            f"Click the link above to add your payment method and activate your subscription."
                        )
                        
                        await query.edit_message_text(message, parse_mode='Markdown')
                    except Exception as e:
                        logger.error(f"Error creating checkout session: {e}")
                        error_msg = str(e)
                        message = (
                            f"❌ **Payment Setup Error**\n\n"
                            f"Error: {error_msg}\n\n"
                            f"Please try again with /start or contact support."
                        )
                        await query.edit_message_text(message, parse_mode='Markdown')
                except Exception as e:
                    error_msg = str(e)
                    logger.error(f"Error creating Stripe subscription: {e}")
                    
                    # Show user-friendly error message
                    message = (
                        f"❌ **Subscription Error**\n\n"
                        f"Error: {error_msg}\n\n"
                        f"Please try again with /start or contact support."
                    )
                    await query.edit_message_text(message, parse_mode='Markdown')
            
            elif payment_method == 'paypal':
                subscription = create_paypal_subscription(subscriber)
                message = (
                    f"✅ **Subscription Created!**\n\n"
                    f"📱 Phone: {subscriber.phone_number}\n"
                    f"📡 Carrier: {subscriber.carrier.capitalize()}\n"
                    f"🅿️ Payment: PayPal\n"
                    f"Status: Pending Approval\n\n"
                    f"🔗 Please approve your subscription:\n{subscription['approval_url']}"
                )
                await query.edit_message_text(message, parse_mode='Markdown')
            
            elif payment_method == 'crypto':
                if crypto_type == 'coinbase':
                    checkout = create_crypto_checkout(subscriber)
                    message = (
                        f"✅ **Subscription Created!**\n\n"
                        f"📱 Phone: {subscriber.phone_number}\n"
                        f"📡 Carrier: {subscriber.carrier.capitalize()}\n"
                        f"₿ Payment: Cryptocurrency (Coinbase)\n"
                        f"Status: Pending Payment\n\n"
                        f"🔗 Complete payment:\n{checkout['hosted_url']}"
                    )
                else:
                    payment_info = create_manual_crypto_subscription(subscriber, currency)
                    message = (
                        f"✅ **Subscription Created!**\n\n"
                        f"📱 Phone: {subscriber.phone_number}\n"
                        f"📡 Carrier: {subscriber.carrier.capitalize()}\n"
                        f"₿ Payment: {currency}\n"
                        f"Status: Pending Payment\n\n"
                        f"💰 Send ${Config.MONTHLY_PRICE} worth of {currency} to:\n"
                        f"`{payment_info['wallet_address']}`\n\n"
                        f"After payment, use /verify_payment with your transaction hash."
                    )
                await query.edit_message_text(message, parse_mode='Markdown')
        
        # Clean up user data
        del user_data_store[user_id]
        
    except Exception as e:
        logger.error(f"Error creating subscription: {e}")
        await query.edit_message_text(
            f"❌ Error creating subscription: {str(e)}\n\n"
            "Please try again with /start"
        )

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Cancel the conversation."""
    user = update.effective_user
    if user.id in user_data_store:
        del user_data_store[user.id]
    
    await update.message.reply_text(
        "❌ Subscription process cancelled.",
        reply_markup=ReplyKeyboardRemove()
    )
    return ConversationHandler.END

async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Check subscription status."""
    user = update.effective_user
    from app import app
    with app.app_context():
        subscriber = Subscriber.query.filter_by(telegram_user_id=str(user.id)).first()
        
        if not subscriber:
            await update.message.reply_text(
                "❌ No subscription found. Use /start to subscribe."
            )
            return
        
        message = (
            f"📊 **Your Subscription Status**\n\n"
            f"📱 Phone: {subscriber.phone_number}\n"
            f"📡 Carrier: {subscriber.carrier.capitalize()}\n"
            f"💳 Payment Method: {subscriber.payment_method.capitalize()}\n"
            f"✅ Status: {subscriber.subscription_status}\n"
            f"📅 Created: {subscriber.created_at.strftime('%Y-%m-%d %H:%M') if subscriber.created_at else 'N/A'}\n"
        )
        
        await update.message.reply_text(message, parse_mode='Markdown')

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show help message."""
    help_text = (
        "🤖 **Subscription Service Bot Commands**\n\n"
        "/start - Start subscription process\n"
        "/status - Check your subscription status\n"
        "/help - Show this help message\n"
        "/cancel - Cancel current operation\n\n"
        "**Features:**\n"
        "• SMS subscription service ($1.60/month)\n"
        "• Multiple payment methods (Stripe, PayPal, Crypto)\n"
        "• Scheduled message delivery\n\n"
        "Need help? Contact support."
    )
    await update.message.reply_text(help_text, parse_mode='Markdown')

def setup_telegram_bot(app_context=None):
    """Set up and start the Telegram bot."""
    if not Config.TELEGRAM_BOT_TOKEN:
        logger.warning("TELEGRAM_BOT_TOKEN not set. Telegram bot will not start.")
        return None
    
    try:
        # Build application - workaround for weak reference issue in python-telegram-bot v21.0
        # The issue is that Application objects can't be weak referenced in some contexts
        # Solution: Build without job_queue first, then manually disable it
        builder = Application.builder().token(Config.TELEGRAM_BOT_TOKEN).concurrent_updates(True)
        
        # Try to build without job_queue
        try:
            application = builder.build()
            # After build, we can access and modify job_queue if needed
            # But the issue happens during build, so we need a different approach
        except TypeError as e:
            if "weak reference" in str(e):
                # If weak reference fails, try to monkey-patch the JobQueue class
                import telegram.ext._jobqueue
                original_set_application = telegram.ext._jobqueue.JobQueue.set_application
                
                def patched_set_application(self, application):
                    # Store direct reference instead of weak reference
                    self._application = application
                
                telegram.ext._jobqueue.JobQueue.set_application = patched_set_application
                
                # Try building again
                application = builder.build()
                
                # Restore original method
                telegram.ext._jobqueue.JobQueue.set_application = original_set_application
            else:
                raise
        
        # Create conversation handler
        conv_handler = ConversationHandler(
            entry_points=[CommandHandler('start', start)],
            states={
                PHONE_NUMBER: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, phone_number_handler)
                ],
                CARRIER: [
                    CallbackQueryHandler(carrier_callback, pattern="^carrier_")
                ],
                EMAIL: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, email_handler),
                    CommandHandler('skip', skip_email)
                ],
                NAME: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, name_handler),
                    CommandHandler('skip', skip_name)
                ],
                PAYMENT_METHOD: [
                    CallbackQueryHandler(payment_method_callback, pattern="^payment_")
                ],
                CRYPTO_CURRENCY: [
                    CallbackQueryHandler(payment_method_callback, pattern="^crypto_")
                ],
            },
            fallbacks=[CommandHandler('cancel', cancel)],
            per_chat=True,  # Track per chat
            per_user=True   # Track per user
        )
        
        # Add handlers - IMPORTANT: Add conversation handler first, then other handlers
        application.add_handler(conv_handler)
        
        # Add standalone command handlers (outside conversation)
        application.add_handler(CommandHandler('status', status))
        application.add_handler(CommandHandler('help', help_command))
        
        return application
    except Exception as e:
        logger.error(f"Error setting up Telegram bot: {e}", exc_info=True)
        return None

async def send_telegram_notification_async(subscriber, message, bot_token):
    """Send a notification to a subscriber via Telegram (async)."""
    if not subscriber.telegram_user_id:
        return False
    
    try:
        from telegram import Bot
        bot = Bot(token=bot_token)
        await bot.send_message(
            chat_id=subscriber.telegram_user_id,
            text=message,
            parse_mode='Markdown'
        )
        return True
    except Exception as e:
        logger.error(f"Error sending Telegram notification: {e}")
        return False

def send_telegram_notification(subscriber, message):
    """Send a notification to a subscriber via Telegram (sync wrapper)."""
    if not subscriber.telegram_user_id or not Config.TELEGRAM_BOT_TOKEN:
        return False
    
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        result = loop.run_until_complete(
            send_telegram_notification_async(subscriber, message, Config.TELEGRAM_BOT_TOKEN)
        )
        loop.close()
        return result
    except Exception as e:
        logger.error(f"Error sending Telegram notification: {e}")
        return False

