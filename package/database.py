import json
import os
import sqlite3

from flask import current_app, g, session


class DatabaseManager:
    
    def __init__(self,client_key=None, config_file="config.json"):
        """
        Initialize the DatabaseManager instance.

        :param config_file: Path to the JSON configuration file.
        """
        # Load configuration from config.json
        with open(config_file) as config_file:
            self.config = json.load(config_file)
            self.global_settings = self.config["Global"]
        print("Self",client_key)
        self.base_db_path = self.global_settings["BASE_DB_PATH"]
        self.default_client_key = self.global_settings["DEFAULT_CLIENT_KEY"]
        self.default_db_path = self.global_settings["DEFAULT_DB_PATH"]

    def get_db_path(self, client_key=None):
        """
        Get the database path for a given client key.

        :param client_key: The client key (optional). If None, uses the default client key.
        :return: Path to the database file.
        """
        client_key = client_key or self.default_client_key
        if client_key == self.default_client_key:
            return self.default_db_path
        return os.path.join(self.base_db_path, f"CareIL_{client_key}.db")

    @staticmethod
    def dict_factory(cursor, row):
        """This is an function use to fonmat the json when retirve from the  myswl database"""
        d = {}
        for idx, col in enumerate(cursor.description):
            d[col[0]] = row[idx]
        return d
    
    def connect_to_db(self, client_key=None):
        """
        Connect to the database for the given client key and return the connection.

        :param client_key: The client key (optional). If None, uses the default client key.
        :raises FileNotFoundError: If the database file does not exist.
        :return: SQLite connection object.
        """
        
        db_path = self.get_db_path(client_key)
        print("connectto db",db_path)
        if not os.path.exists(db_path):
            raise FileNotFoundError(f"Database file '{db_path}' does not exist.")

        conn = sqlite3.connect(db_path)
        self.ensure_account_verification_schema(conn)
        self.ensure_access_request_schema(conn)
        self.ensure_legal_acceptance_schema(conn)
        self.ensure_portal_invitation_schema(conn)
        self.ensure_google_calendar_schema(conn)
        self.ensure_morning_schema(conn)
        self.ensure_pending_appointment_schema(conn)
        self.ensure_patient_profile_schema(conn)
        self.ensure_session_summary_schema(conn)
        self.ensure_clinical_forms_schema(conn)
        self.ensure_whatsapp_webhook_schema(conn)
        self.ensure_meta_social_schema(conn)
        if (client_key or self.default_client_key) == self.default_client_key:
            self.ensure_store_schema(conn)
        #conn.row_factory = sqlite3.Row  # Enable dict-like row access
        conn.row_factory = self.dict_factory
        return conn

    @staticmethod
    def ensure_store_schema(conn):
        """Create the central CareIL catalogue and one-time checkout tables."""
        conn.executescript('''
            CREATE TABLE IF NOT EXISTS store_products (
                product_id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                description TEXT,
                kind TEXT NOT NULL DEFAULT 'physical'
                    CHECK (kind IN ('physical', 'license', 'service', 'test')),
                price REAL NOT NULL CHECK (price >= 0),
                shipping REAL NOT NULL DEFAULT 0 CHECK (shipping >= 0),
                currency TEXT NOT NULL DEFAULT 'ILS',
                image_url TEXT,
                is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
                is_public INTEGER NOT NULL DEFAULT 1 CHECK (is_public IN (0, 1)),
                is_test INTEGER NOT NULL DEFAULT 0 CHECK (is_test IN (0, 1)),
                sort_order INTEGER NOT NULL DEFAULT 0,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS store_orders (
                order_id INTEGER PRIMARY KEY AUTOINCREMENT,
                public_token_hash TEXT NOT NULL UNIQUE,
                product_id INTEGER NOT NULL,
                product_code TEXT NOT NULL,
                product_name TEXT NOT NULL,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL COLLATE NOCASE,
                phone TEXT NOT NULL,
                address TEXT,
                city TEXT,
                postal_code TEXT,
                fulfillment_method TEXT NOT NULL DEFAULT 'delivery',
                pickup_location_id INTEGER,
                pickup_name TEXT,
                pickup_address TEXT,
                subtotal REAL NOT NULL,
                shipping REAL NOT NULL DEFAULT 0,
                total REAL NOT NULL,
                currency TEXT NOT NULL DEFAULT 'ILS',
                status TEXT NOT NULL DEFAULT 'pending',
                morning_session_id TEXT,
                morning_checkout_url TEXT,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                paid_at DATETIME,
                FOREIGN KEY (product_id) REFERENCES store_products(product_id)
            );

            CREATE TABLE IF NOT EXISTS store_pickup_locations (
                pickup_location_id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                address TEXT NOT NULL,
                city TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
                sort_order INTEGER NOT NULL DEFAULT 0,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE INDEX IF NOT EXISTS idx_store_products_public
                ON store_products(is_active, is_public, sort_order);
            CREATE INDEX IF NOT EXISTS idx_store_orders_status
                ON store_orders(status, created_at);
        ''')
        order_columns = {
            row[1] for row in conn.execute('PRAGMA table_info(store_orders)').fetchall()
        }
        for column, definition in {
            'fulfillment_method': "TEXT NOT NULL DEFAULT 'delivery'",
            'pickup_location_id': 'INTEGER',
            'pickup_name': 'TEXT',
            'pickup_address': 'TEXT',
        }.items():
            if column not in order_columns:
                conn.execute(f'ALTER TABLE store_orders ADD COLUMN {column} {definition}')
        defaults = (
            ('breathing-kit', 'ערכת רגע לנשום',
             'ערכת נשימה ומיינדפולנס הכוללת מנורת נשימה וכרטיסיות תרגול.',
             'physical', 159, 35, 'ILS',
             '/static/images/breathe/breathing-kit.webp', 1, 1, 0, 10),
            ('basic-year', 'רישיון CareIL Basic לשנה',
             'רישיון שימוש לשנה אחת בתשלום חד-פעמי וללא חידוש אוטומטי.',
             'license', 590, 0, 'ILS', None, 1, 1, 0, 20),
            ('professional-year', 'רישיון CareIL Professional לשנה',
             'רישיון שימוש לשנה אחת בתשלום חד-פעמי וללא חידוש אוטומטי.',
             'license', 890, 0, 'ILS', None, 1, 1, 0, 30),
        )
        conn.executemany('''
            INSERT INTO store_products
                (code,name,description,kind,price,shipping,currency,image_url,
                 is_active,is_public,is_test,sort_order)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(code) DO NOTHING
        ''', defaults)
        conn.execute('''
            INSERT INTO store_pickup_locations
                (code,name,address,city,is_active,sort_order)
            VALUES('atlit-shahaf-22','איסוף עצמי מעתלית','שחף 22','עתלית',1,10)
            ON CONFLICT(code) DO NOTHING
        ''')
        conn.commit()

    @staticmethod
    def list_store_products(conn, *, public_only=False):
        sql = 'SELECT * FROM store_products WHERE is_active=1'
        if public_only:
            sql += ' AND is_public=1 AND is_test=0'
        sql += ' ORDER BY is_test DESC, sort_order, product_id'
        return conn.execute(sql).fetchall()

    @staticmethod
    def get_store_product(conn, code, *, include_private=False):
        sql = 'SELECT * FROM store_products WHERE code=? AND is_active=1'
        if not include_private:
            sql += ' AND is_public=1 AND is_test=0'
        return conn.execute(sql + ' LIMIT 1', (code,)).fetchone()

    @staticmethod
    def create_store_product(conn, *, code, name, description, kind, price,
                             shipping, image_url, is_public, is_test):
        cursor = conn.execute('''
            INSERT INTO store_products
                (code,name,description,kind,price,shipping,currency,image_url,
                 is_active,is_public,is_test,sort_order)
            VALUES(?,?,?,?,?,?,'ILS',?,1,?,?,100)
        ''', (code, name, description, kind, price, shipping,
              image_url or None, int(bool(is_public)), int(bool(is_test))))
        conn.commit()
        return cursor.lastrowid

    @staticmethod
    def list_store_pickup_locations(conn, *, active_only=True):
        sql = 'SELECT * FROM store_pickup_locations'
        if active_only:
            sql += ' WHERE is_active=1'
        return conn.execute(
            sql + ' ORDER BY sort_order, pickup_location_id').fetchall()

    @staticmethod
    def get_store_pickup_location(conn, pickup_location_id):
        return conn.execute('''
            SELECT * FROM store_pickup_locations
            WHERE pickup_location_id=? AND is_active=1 LIMIT 1
        ''', (pickup_location_id,)).fetchone()

    @staticmethod
    def create_store_pickup_location(conn, *, code, name, address, city,
                                     sort_order=100):
        cursor = conn.execute('''
            INSERT INTO store_pickup_locations
                (code,name,address,city,is_active,sort_order)
            VALUES(?,?,?,?,1,?)
        ''', (code, name, address, city, sort_order))
        conn.commit()
        return cursor.lastrowid

    @staticmethod
    def create_store_order(conn, *, public_token_hash, product, full_name,
                           email, phone, address, city, postal_code,
                           fulfillment_method='delivery', pickup_location=None):
        subtotal = round(float(product.get('subtotal', product.get('price', 0))), 2)
        shipping = (round(float(product['shipping']), 2)
                    if fulfillment_method == 'delivery' else 0)
        pickup_id = pickup_location['pickup_location_id'] if pickup_location else None
        pickup_name = pickup_location['name'] if pickup_location else None
        pickup_address = (f"{pickup_location['address']}, {pickup_location['city']}"
                          if pickup_location else None)
        cursor = conn.execute('''
            INSERT INTO store_orders
                (public_token_hash,product_id,product_code,product_name,
                 full_name,email,phone,address,city,postal_code,
                 fulfillment_method,pickup_location_id,pickup_name,pickup_address,
                 subtotal,shipping,total,currency)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        ''', (public_token_hash, product['product_id'], product['code'],
              product['name'], full_name, email, phone, address, city,
              postal_code, fulfillment_method, pickup_id, pickup_name,
              pickup_address, subtotal, shipping, round(subtotal + shipping, 2),
              product['currency']))
        conn.commit()
        return cursor.lastrowid

    @staticmethod
    def save_store_checkout(conn, *, order_id, provider_session_id, checkout_url):
        conn.execute('''
            UPDATE store_orders
            SET status='checkout_created', morning_session_id=?,
                morning_checkout_url=?
            WHERE order_id=? AND status='pending'
        ''', (provider_session_id, checkout_url, order_id))
        conn.commit()

    @staticmethod
    def get_store_order_by_token_hash(conn, token_hash):
        return conn.execute(
            'SELECT * FROM store_orders WHERE public_token_hash=? LIMIT 1',
            (token_hash,),
        ).fetchone()

    @staticmethod
    def ensure_meta_social_schema(conn):
        """Create the owner-only Facebook publishing connection and approval queue."""
        conn.executescript('''
            CREATE TABLE IF NOT EXISTS meta_social_connections (
                connection_id INTEGER PRIMARY KEY CHECK (connection_id = 1),
                page_id TEXT NOT NULL,
                page_name TEXT NOT NULL,
                page_access_token_encrypted TEXT NOT NULL,
                connected_by TEXT NOT NULL,
                granted_scopes TEXT,
                connected_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS social_post_drafts (
                draft_id INTEGER PRIMARY KEY AUTOINCREMENT,
                message TEXT NOT NULL,
                image_url TEXT,
                status TEXT NOT NULL DEFAULT 'draft',
                created_by TEXT NOT NULL,
                approval_reference TEXT,
                approved_by TEXT,
                approved_at DATETIME,
                meta_post_id TEXT,
                published_at DATETIME,
                error_message TEXT,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE INDEX IF NOT EXISTS idx_social_post_drafts_status
                ON social_post_drafts(status, created_at);
        ''')
        conn.commit()

    @staticmethod
    def ensure_patient_profile_schema(conn):
        """Add optional demographic and parent details to existing clinic databases."""
        columns = {
            row[1] for row in conn.execute("PRAGMA table_info(patient)").fetchall()
        }
        migrations = {
            'pat_gender': "TEXT",
            'parent1_name': "TEXT",
            'parent2_name': "TEXT",
        }
        changed = False
        for column, definition in migrations.items():
            if columns and column not in columns:
                conn.execute(f"ALTER TABLE patient ADD COLUMN {column} {definition}")
                changed = True
        if changed:
            conn.commit()

    @staticmethod
    def ensure_whatsapp_webhook_schema(conn):
        """Store only non-content metadata for verified WhatsApp webhook events."""
        conn.executescript('''
            CREATE TABLE IF NOT EXISTS whatsapp_webhook_events (
                event_key TEXT PRIMARY KEY,
                payload_sha256 TEXT NOT NULL,
                phone_number_id TEXT,
                message_id TEXT,
                event_type TEXT NOT NULL,
                delivery_status TEXT,
                sender_phone_hash TEXT,
                received_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_whatsapp_events_received
                ON whatsapp_webhook_events(received_at);
            CREATE INDEX IF NOT EXISTS idx_whatsapp_events_message
                ON whatsapp_webhook_events(message_id);
        ''')
        conn.execute('PRAGMA optimize')
        conn.commit()

    @staticmethod
    def ensure_morning_schema(conn):
        """Store one encrypted Morning connection and issued receipts per clinic."""
        conn.executescript('''
            CREATE TABLE IF NOT EXISTS morning_connections (
                connection_id INTEGER PRIMARY KEY CHECK (connection_id = 1),
                client_id_encrypted TEXT NOT NULL,
                client_secret_encrypted TEXT NOT NULL,
                environment TEXT NOT NULL DEFAULT 'production',
                connected_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS morning_receipts (
                receipt_id INTEGER PRIMARY KEY AUTOINCREMENT,
                app_id INTEGER NOT NULL UNIQUE,
                pat_id INTEGER NOT NULL,
                morning_document_id TEXT,
                document_number INTEGER,
                document_url TEXT,
                amount REAL NOT NULL,
                currency TEXT NOT NULL DEFAULT 'ILS',
                payment_type INTEGER NOT NULL,
                payment_date TEXT NOT NULL,
                session_date TEXT NOT NULL,
                description TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                error_message TEXT,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                issued_at DATETIME,
                FOREIGN KEY (app_id) REFERENCES appointment(app_id),
                FOREIGN KEY (pat_id) REFERENCES patient(pat_id)
            );
            CREATE INDEX IF NOT EXISTS idx_morning_receipts_patient
                ON morning_receipts(pat_id, created_at);
        ''')
        conn.commit()

    @staticmethod
    def ensure_access_request_schema(conn):
        """Create the central approval queue used before tenant provisioning."""
        conn.executescript('''
            CREATE TABLE IF NOT EXISTS access_requests (
                request_id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL COLLATE NOCASE,
                phone TEXT,
                clinic_name TEXT,
                note TEXT,
                language TEXT NOT NULL DEFAULT 'en',
                status TEXT NOT NULL DEFAULT 'pending',
                token_hash TEXT,
                token_expires_at DATETIME,
                approved_at DATETIME,
                declined_at DATETIME,
                used_at DATETIME,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                requester_ip TEXT,
                user_agent TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_access_requests_status
                ON access_requests(status, created_at);
            CREATE UNIQUE INDEX IF NOT EXISTS idx_access_requests_token
                ON access_requests(token_hash) WHERE token_hash IS NOT NULL;
        ''')
        columns = {
            row[1] for row in conn.execute("PRAGMA table_info(access_requests)").fetchall()
        }
        if columns and 'preferred_plan' not in columns:
            conn.execute(
                "ALTER TABLE access_requests ADD COLUMN preferred_plan TEXT NOT NULL DEFAULT 'basic'"
            )
        conn.commit()

    @staticmethod
    def ensure_pending_appointment_schema(conn):
        """Keep the portal request language for decision notifications."""
        columns = {
            row[1] for row in conn.execute("PRAGMA table_info(pendingappointment)").fetchall()
        }
        if columns and 'language' not in columns:
            conn.execute(
                "ALTER TABLE pendingappointment ADD COLUMN language TEXT NOT NULL DEFAULT 'EN'"
            )
            conn.commit()

    @staticmethod
    def ensure_legal_acceptance_schema(conn):
        """Create an auditable record of versioned legal and consent choices."""
        conn.executescript('''
            CREATE TABLE IF NOT EXISTS legal_acceptances (
                acceptance_id INTEGER PRIMARY KEY AUTOINCREMENT,
                userid TEXT NOT NULL,
                document_type TEXT NOT NULL,
                document_version TEXT NOT NULL,
                language TEXT NOT NULL DEFAULT 'en',
                accepted_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                ip_address TEXT,
                user_agent TEXT,
                FOREIGN KEY (userid) REFERENCES accounts(userid)
            );
            CREATE INDEX IF NOT EXISTS idx_legal_acceptances_user
                ON legal_acceptances(userid, document_type, document_version);

            CREATE TABLE IF NOT EXISTS access_requests (
                request_id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL COLLATE NOCASE,
                phone TEXT,
                clinic_name TEXT,
                note TEXT,
                language TEXT NOT NULL DEFAULT 'en',
                status TEXT NOT NULL DEFAULT 'pending',
                token_hash TEXT,
                token_expires_at DATETIME,
                approved_at DATETIME,
                declined_at DATETIME,
                used_at DATETIME,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                requester_ip TEXT,
                user_agent TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_access_requests_status
                ON access_requests(status, created_at);
            CREATE UNIQUE INDEX IF NOT EXISTS idx_access_requests_token
                ON access_requests(token_hash) WHERE token_hash IS NOT NULL;
        ''')
        account_columns = {
            row[1] for row in conn.execute("PRAGMA table_info(accounts)").fetchall()
        }
        if account_columns and 'marketing_consent' not in account_columns:
            conn.execute(
                "ALTER TABLE accounts ADD COLUMN marketing_consent INTEGER NOT NULL DEFAULT 0"
            )
        acceptance_columns = {
            row[1] for row in conn.execute("PRAGMA table_info(legal_acceptances)").fetchall()
        }
        if acceptance_columns and 'language' not in acceptance_columns:
            conn.execute(
                "ALTER TABLE legal_acceptances ADD COLUMN language TEXT NOT NULL DEFAULT 'en'"
            )
        conn.commit()

    @staticmethod
    def ensure_account_verification_schema(conn):
        """Add account lifecycle fields to existing tenant databases."""
        account_columns = {
            row[1] for row in conn.execute("PRAGMA table_info(accounts)").fetchall()
        }
        migrations = {
            'email_verified': "INTEGER NOT NULL DEFAULT 0",
            'deletion_requested_at': "DATETIME",
            'deletion_purge_at': "DATETIME",
            'deletion_token_hash': "TEXT",
            'is_demo': "INTEGER NOT NULL DEFAULT 0",
            'plan_code': "TEXT NOT NULL DEFAULT 'basic'",
            'plan_updated_at': "DATETIME",
        }
        changed = False
        for column, definition in migrations.items():
            if account_columns and column not in account_columns:
                conn.execute(f"ALTER TABLE accounts ADD COLUMN {column} {definition}")
                changed = True
        if changed:
            conn.commit()

    @staticmethod
    def ensure_google_calendar_schema(conn):
        """Add Google Calendar connection and event mapping storage."""
        conn.execute('''
            CREATE TABLE IF NOT EXISTS google_calendar_connections (
                userid TEXT PRIMARY KEY,
                refresh_token_encrypted TEXT NOT NULL,
                calendar_id TEXT NOT NULL DEFAULT 'primary',
                connected_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (userid) REFERENCES accounts(userid)
            )
        ''')
        appointment_columns = {
            row[1] for row in conn.execute("PRAGMA table_info(appointment)").fetchall()
        }
        if 'google_event_id' not in appointment_columns:
            conn.execute("ALTER TABLE appointment ADD COLUMN google_event_id TEXT")
        conn.commit()

    @staticmethod
    def ensure_session_summary_schema(conn):
        """Allow a session summary to reference its clinic appointment."""
        columns = {
            row[1] for row in conn.execute("PRAGMA table_info(medrecords)").fetchall()
        }
        if columns and 'app_id' not in columns:
            conn.execute("ALTER TABLE medrecords ADD COLUMN app_id INTEGER")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_medrecords_appointment ON medrecords(app_id)"
        )
        conn.commit()

    @staticmethod
    def ensure_clinical_forms_schema(conn):
        """Create patient diagnoses and secure questionnaire storage."""
        conn.executescript('''
        CREATE TABLE IF NOT EXISTS diagnosis_types (
            diagnosis_type_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL COLLATE NOCASE UNIQUE,
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS patient_diagnoses (
            diagnosis_id INTEGER PRIMARY KEY AUTOINCREMENT,
            pat_id INTEGER NOT NULL,
            diagnosis_type_id INTEGER NOT NULL,
            diagnosed_on DATE,
            notes TEXT,
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (pat_id) REFERENCES patient(pat_id),
            FOREIGN KEY (diagnosis_type_id) REFERENCES diagnosis_types(diagnosis_type_id)
        );
        CREATE INDEX IF NOT EXISTS idx_patient_diagnoses_patient
            ON patient_diagnoses(pat_id);

        CREATE TABLE IF NOT EXISTS questionnaire_templates (
            template_id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            instructions TEXT,
            questions_json TEXT NOT NULL,
            created_by TEXT,
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(title),
            FOREIGN KEY (created_by) REFERENCES accounts(userid)
        );
        CREATE TABLE IF NOT EXISTS patient_questionnaires (
            questionnaire_id INTEGER PRIMARY KEY AUTOINCREMENT,
            pat_id INTEGER NOT NULL,
            template_id INTEGER,
            title TEXT NOT NULL,
            instructions TEXT,
            questions_json TEXT NOT NULL,
            answers_json TEXT,
            status TEXT NOT NULL DEFAULT 'assigned',
            assigned_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            completed_at DATETIME,
            FOREIGN KEY (pat_id) REFERENCES patient(pat_id),
            FOREIGN KEY (template_id) REFERENCES questionnaire_templates(template_id)
        );
        CREATE INDEX IF NOT EXISTS idx_patient_questionnaires_patient
            ON patient_questionnaires(pat_id, status);
        ''')
        conn.commit()

    @staticmethod
    def ensure_portal_invitation_schema(conn):
        """Create secure portal invitation storage in existing databases."""
        conn.executescript('''
        CREATE TABLE IF NOT EXISTS portal_invitations (
            invitation_id INTEGER PRIMARY KEY AUTOINCREMENT,
            pat_id INTEGER NOT NULL,
            token_hash TEXT NOT NULL UNIQUE,
            expires_at DATETIME NOT NULL,
            used_at DATETIME,
            revoked_at DATETIME,
            created_by TEXT,
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (pat_id) REFERENCES patient(pat_id),
            FOREIGN KEY (created_by) REFERENCES accounts(userid)
        );
        CREATE INDEX IF NOT EXISTS idx_portal_invitations_patient
            ON portal_invitations(pat_id);
        CREATE INDEX IF NOT EXISTS idx_portal_invitations_active
            ON portal_invitations(token_hash, expires_at)
            WHERE used_at IS NULL AND revoked_at IS NULL;
        ''')
        conn.commit()

    def create_client_database(self, client_key):
        """
        Create a database for a specific client key if it does not exist.

        :param client_key: The client key for which to create the database.
        """
        client_db_path = self.get_db_path(client_key)
        if not os.path.exists(client_db_path):
            os.makedirs(self.base_db_path, exist_ok=True)
            conn = sqlite3.connect(client_db_path)
            self.initialize_database_schema(conn)
            conn.close()

    def create_default_database(self):
        """
        Create the default database if it does not exist.
        """
        default_db_path = self.get_db_path(self.default_client_key)
        if not os.path.exists(default_db_path):
            os.makedirs(self.base_db_path, exist_ok=True)
            conn = sqlite3.connect(default_db_path)
            self.initialize_database_schema(conn)
            conn.close()

    def initialize_database_schema(self, conn):
        """
        Initialize the database schema with required tables.
        """
        cursor = conn.cursor()
        cursor.executescript('''
        CREATE TABLE IF NOT EXISTS accounts (
            userid TEXT PRIMARY KEY,
            password TEXT,
            salt TEXT, 
            phone_number TEXT,
            email TEXT,
            name TEXT,
            client_key TEXT,
            email_verified INTEGER NOT NULL DEFAULT 0,
            deletion_requested_at DATETIME,
            deletion_purge_at DATETIME,
            deletion_token_hash TEXT,
            is_demo INTEGER NOT NULL DEFAULT 0,
            marketing_consent INTEGER NOT NULL DEFAULT 0,
            plan_code TEXT NOT NULL DEFAULT 'basic',
            plan_updated_at DATETIME
        );
        CREATE TABLE IF NOT EXISTS users (
            userid TEXT PRIMARY KEY,
            client_key TEXT
        );
        CREATE TABLE IF NOT EXISTS patient (
            pat_id INTEGER PRIMARY KEY AUTOINCREMENT,
            pat_first_name TEXT NOT NULL,
            pat_last_name TEXT NOT NULL,
            pat_insurance_no TEXT NOT NULL,
            pat_ph_no TEXT NOT NULL,
            pat_date DATE DEFAULT (datetime('now','localtime')),
            pat_email TEXT NOT NULL,
            pat_dob DATE,
            pat_address TEXT NOT NULL,
            pat_gender TEXT,
            parent1_name TEXT,
            parent2_name TEXT,
            client_key TEXT
        );

        CREATE TABLE IF NOT EXISTS doctor (
            doc_id INTEGER PRIMARY KEY AUTOINCREMENT,
            doc_first_name TEXT NOT NULL,            
            doc_last_name TEXT NOT NULL,
            doc_ph_no TEXT NOT NULL,
            doc_email TEXT NOT NULL,
            doc_date DATE DEFAULT (datetime('now','localtime')),
            doc_address TEXT NOT NULL,
            userid TEXT NOT NULL, 
            FOREIGN KEY (userid) REFERENCES accounts(userid)
        );

        CREATE TABLE IF NOT EXISTS appointment (
            app_id INTEGER PRIMARY KEY AUTOINCREMENT,
            pat_id INTEGER NOT NULL,
            doc_id INTEGER NOT NULL,
            appointment_date DATE NOT NULL,
            FOREIGN KEY(pat_id) REFERENCES patient(pat_id),
            FOREIGN KEY(doc_id) REFERENCES doctor(doc_id)
        );

        CREATE TABLE IF NOT EXISTS medrecords (
            rec_id INTEGER PRIMARY KEY AUTOINCREMENT,
            pat_id INTEGER NOT NULL,
            app_id INTEGER,
            create_date DATE NOT NULL,
            body TEXT,
            FOREIGN KEY(pat_id) REFERENCES patient(pat_id),
            FOREIGN KEY(app_id) REFERENCES appointment(app_id)
        );

        CREATE TABLE IF NOT EXISTS recordstamplates (
            rec_id INTEGER PRIMARY KEY AUTOINCREMENT,
            appointment_type TEXT,
            template TEXT
        );
                             
        CREATE TABLE if not exists Patientfiles
        ("pat_id"	TEXT,
        "filename"	TEXT,
        "filepath"	TEXT,
        "createdate" TEXT,
        "userid"	TEXT);
                             
        CREATE TABLE if not exists messages
        ("rec_id"	INTEGER,
        "pat_id"	INTEGER NOT NULL,
        "create_date"	DATE NOT NULL,
        "message"	TEXT,
        "app_id"	INTEGER,
        "status"	INTEGER DEFAULT 0,
        PRIMARY KEY("rec_id" AUTOINCREMENT)); 

        CREATE TABLE if not exists  pendingappointment
            ("app_id"	INTEGER,
            "pat_id"	INTEGER NOT NULL,
            "doc_id"	INTEGER NOT NULL,
            "appointment_date"	DATE NOT NULL,
            "status"	INTEGER DEFAULT 0,
            "language" TEXT NOT NULL DEFAULT 'EN',
            FOREIGN KEY("doc_id") REFERENCES "doctor"("doc_id"),
            FOREIGN KEY("pat_id") REFERENCES "patient"("pat_id"),
            PRIMARY KEY("app_id" AUTOINCREMENT)); 
           
            CREATE TABLE settings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                key TEXT NOT NULL UNIQUE,
                value TEXT
            );
          INSERT INTO settings (key, value) VALUES 
            ('MAIL_SERVER', 'smtp.gmail.com'),
            ('MAIL_PORT', '587'),
            ('MAIL_USE_TLS', 'True'),
            ('MAIL_USERNAME', ''),
            ('MAIL_PASSWORD', '');  
          
            CREATE TABLE clinicinfo (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            address TEXT NOT NULL,
            phone TEXT NOT NULL,
            email TEXT NOT NULL,
            website TEXT NOT NULL);     
     
            CREATE TABLE verification_codes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                code TEXT,
                expiration_time DATETIME,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(user_id) REFERENCES doctor(doc_id)
            );

            CREATE TABLE IF NOT EXISTS legal_acceptances (
                acceptance_id INTEGER PRIMARY KEY AUTOINCREMENT,
                userid TEXT NOT NULL,
                document_type TEXT NOT NULL,
                document_version TEXT NOT NULL,
                language TEXT NOT NULL DEFAULT 'en',
                accepted_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                ip_address TEXT,
                user_agent TEXT,
                FOREIGN KEY (userid) REFERENCES accounts(userid)
            );

            CREATE INDEX IF NOT EXISTS idx_legal_acceptances_user
                ON legal_acceptances(userid, document_type, document_version);

            CREATE TABLE IF NOT EXISTS portal_invitations (
                invitation_id INTEGER PRIMARY KEY AUTOINCREMENT,
                pat_id INTEGER NOT NULL,
                token_hash TEXT NOT NULL UNIQUE,
                expires_at DATETIME NOT NULL,
                used_at DATETIME,
                revoked_at DATETIME,
                created_by TEXT,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (pat_id) REFERENCES patient(pat_id),
                FOREIGN KEY (created_by) REFERENCES accounts(userid)
            );

            CREATE INDEX IF NOT EXISTS idx_portal_invitations_patient
                ON portal_invitations(pat_id);

            CREATE INDEX IF NOT EXISTS idx_portal_invitations_active
                ON portal_invitations(token_hash, expires_at)
                WHERE used_at IS NULL AND revoked_at IS NULL;
        ''')
        conn.commit()

    def get_db_connection(self):
        """
        Get the current database connection based on the session client key.
        """
        if "db" not in g:
            client_key = session.get("clientKey", self.default_client_key)
            g.db = self.connect_to_db(client_key)
        return g.db

    def close_db_connection(self, exception=None):
        """
        Close the database connection at the end of the request.
        """
        db = g.pop("db", None)
        if db is not None:
            db.close()

