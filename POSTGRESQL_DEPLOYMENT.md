# 🗄️ PostgreSQL Database Setup for Render

## 📋 Overview
Your Akaah Funeral Services application now supports PostgreSQL database for production deployment on Render. This provides persistent, scalable data storage.

## 🔧 What's Been Updated

### 1. **render.yaml** - Database Configuration
```yaml
databases:
  - name: akaah-db
    databaseName: akaah_funeral_services
    user: akaah_user
```

### 2. **requirements.txt** - PostgreSQL Support
```
psycopg2-binary>=2.9.0
```

### 3. **app_flask.py** - Dual Database Support
- **SQLite** for local development
- **PostgreSQL** for production (when DATABASE_URL is set)

## 🚀 Deployment Steps

### 1. **Push Updated Code to Git**
```bash
git add .
git commit -m "Add PostgreSQL database support"
git push origin main
```

### 2. **Deploy to Render**
1. Go to your Render dashboard
2. Your service will automatically detect the updated `render.yaml`
3. Render will create a PostgreSQL database
4. The app will connect using the `DATABASE_URL` environment variable

### 3. **Database Features**
- ✅ **Automatic table creation** on first deploy
- ✅ **Persistent data storage** (won't reset on redeploy)
- ✅ **Automatic backups** by Render
- ✅ **Scalable performance**
- ✅ **Secure connection**

## 🔄 Data Migration (Optional)

If you have existing local data you want to migrate:

1. **Export local SQLite data:**
```bash
python -c "
import sqlite3
import json
conn = sqlite3.connect('data/akaah.sqlite3')
# Export your data here
conn.close()
"
```

2. **Import to PostgreSQL** (via Render dashboard or psql)

## 🌐 Access Your Database

### **Render Dashboard:**
1. Go to your Render dashboard
2. Click on "akaah-db" 
3. View connection details and manage database

### **External Access:**
```bash
psql "postgresql://username:password@host:port/database"
```

## 📊 Database Schema

The application creates these tables automatically:
- `customers` - Customer information
- `invoices` - Financial records  
- `payments` - Payment tracking
- `casket_sales` - Casket transactions
- `ambulance_services` - Transportation records
- `users` - Admin accounts
- `communication_logs` - Message history
- `notifications` - System notifications
- `gallery_items` - Product catalog

## 🔒 Security Features

- **Encrypted connections** (SSL/TLS)
- **Environment variable** configuration
- **Automatic backups** by Render
- **Role-based access** in PostgreSQL

## 📈 Benefits Over SQLite

| Feature | SQLite (Local) | PostgreSQL (Render) |
|---------|----------------|-------------------|
| **Persistence** | Limited | ✅ Permanent |
| **Scalability** | Single file | ✅ Enterprise |
| **Backups** | Manual | ✅ Automatic |
| **Concurrent Users** | Limited | ✅ Multiple |
| **Performance** | Basic | ✅ Optimized |

## 🛠️ Local Development

The app still uses SQLite locally:
```bash
python app_flask.py  # Uses SQLite
```

When deployed to Render:
```bash
# Automatically uses PostgreSQL
```

## 📞 Support

- **Render Documentation:** https://render.com/docs/databases
- **PostgreSQL Docs:** https://www.postgresql.org/docs/
- **Application Issues:** Check Render logs for database connection errors
