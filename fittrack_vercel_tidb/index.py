
# =====================================================
# TIDB CLOUD DATABASE CONFIGURATION
# =====================================================

database_url = os.environ.get("DATABASE_URL")

try:
    if database_url:
        parsed_url = make_url(database_url)

        if parsed_url.drivername == "mysql":
            parsed_url = parsed_url.set(
                drivername="mysql+pymysql"
            )

        if parsed_url.drivername != "mysql+pymysql":
            raise ValueError(
                "DATABASE_URL must use mysql+pymysql."
            )

        query = dict(parsed_url.query)
        query["ssl_verify_cert"] = "true"
        query["ssl_verify_identity"] = "true"

        database_url = parsed_url.set(query=query)

    else:
        required_variables = [
            "DB_HOST",
            "DB_USER",
            "DB_PASSWORD",
            "DB_NAME"
        ]

        missing_variables = [
            key for key in required_variables
            if not os.environ.get(key)
        ]

        if missing_variables:
            raise RuntimeError(
                "Missing TiDB environment variables: "
                + ", ".join(missing_variables)
            )

        database_url = URL.create(
            drivername="mysql+pymysql",
            username=os.environ["DB_USER"],
            password=os.environ["DB_PASSWORD"],
            host=os.environ["DB_HOST"],
            port=int(os.environ.get("DB_PORT", "4000")),
            database=os.environ["DB_NAME"],
            query={
                "ssl_verify_cert": "true",
                "ssl_verify_identity": "true"
            }
        )

    app.config["SQLALCHEMY_DATABASE_URI"] = database_url

    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
        "pool_pre_ping": True,
        "pool_recycle": 280,
        "pool_size": 2,
        "max_overflow": 0,
        "pool_timeout": 10,
        "connect_args": {
            "connect_timeout": 10
        }
    }

    DATABASE_CONFIGURED = True

except Exception as error:
    DATABASE_CONFIGURED = False

    logger.exception("TiDB configuration failed.")

    # Stop startup rather than silently switching to SQLite.
    raise RuntimeError(
        "FitTrack requires a valid TiDB Cloud configuration."
    ) from error


db = SQLAlchemy(app)
