
import os
from datetime import datetime, timezone
from typing import Any

import jwt
import numpy as np
import psycopg2

from fastapi import FastAPI, Depends, HTTPException, Header, Query
from fastapi.middleware.cors import CORSMiddleware
from jwt import PyJWKClient
from psycopg2.extras import RealDictCursor, Json
from pydantic import BaseModel, Field
from sklearn.datasets import make_classification
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split


# ============================================================
# 1. APPLICATION CONFIGURATION
# ============================================================

PROJECT_NAME = os.getenv("PROJECT_NAME", "uts-sbdt")

DATABASE_NAME = os.getenv("POSTGRES_DB", "inference_db")
DATABASE_USER = os.getenv("APP_DB_USER", "app_user")
DATABASE_PASSWORD = os.getenv("APP_DB_PASSWORD", "")

PRIMARY_HOST = os.getenv("PRIMARY_HOST", "postgres-primary")
PRIMARY_PORT = int(os.getenv("PRIMARY_PORT", "5432"))

REPLICA_HOST = os.getenv("REPLICA_HOST", "postgres-replica")
REPLICA_PORT = int(os.getenv("REPLICA_PORT", "5432"))

KEYCLOAK_REALM = os.getenv("KEYCLOAK_REALM", "uts-realm")
KEYCLOAK_CLIENT_ID = os.getenv("KEYCLOAK_CLIENT_ID", "uts-backend")

KEYCLOAK_ISSUER_URL = os.getenv(
    "KEYCLOAK_ISSUER_URL",
    "http://auth.lokal:8081/realms/uts-realm"
).rstrip("/")

KEYCLOAK_INTERNAL_URL = os.getenv(
    "KEYCLOAK_INTERNAL_URL",
    "http://keycloak:8080"
).rstrip("/")

JWKS_URL = (
    f"{KEYCLOAK_INTERNAL_URL}/realms/{KEYCLOAK_REALM}"
    "/protocol/openid-connect/certs"
)


# ============================================================
# 2. FASTAPI INITIALIZATION
# ============================================================

app = FastAPI(
    title="UTS SBDT - Machine Learning API",
    description=(
        "Backend API untuk Machine Learning inference, "
        "PostgreSQL Primary-Replica, dan Keycloak JWT authentication."
    ),
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================
# 3. DATABASE CONNECTION
# ============================================================

def get_database_connection(host: str, port: int):
    """
    Membuat koneksi PostgreSQL berdasarkan host yang diberikan.
    Fungsi ini digunakan untuk memisahkan koneksi Primary dan Replica.
    """

    try:
        connection = psycopg2.connect(
            host=host,
            port=port,
            dbname=DATABASE_NAME,
            user=DATABASE_USER,
            password=DATABASE_PASSWORD,
            connect_timeout=5
        )

        return connection

    except psycopg2.Error as error:
        raise HTTPException(
            status_code=503,
            detail=f"Database connection failed: {str(error)}"
        )


def get_primary_connection():
    """
    Koneksi untuk operasi WRITE.
    Semua hasil inference disimpan ke PostgreSQL Primary.
    """

    return get_database_connection(
        PRIMARY_HOST,
        PRIMARY_PORT
    )


def get_replica_connection():
    """
    Koneksi untuk operasi READ.
    Riwayat inference dibaca dari PostgreSQL Replica.
    """

    return get_database_connection(
        REPLICA_HOST,
        REPLICA_PORT
    )


# ============================================================
# 4. KEYCLOAK JWT AUTHENTICATION
# ============================================================

jwks_client = PyJWKClient(
    JWKS_URL,
    cache_keys=True,
    lifespan=300
)


def verify_token(authorization: str = Header(default=None)):
    """
    Memvalidasi JWT menggunakan public key dari Keycloak JWKS.

    Validasi meliputi:
    - Signature JWT
    - Algoritma RS256
    - Issuer
    - Audience
    - Masa berlaku token
    """

    if not authorization:
        raise HTTPException(
            status_code=401,
            detail="Authorization header is required"
        )

    if not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Authorization must use Bearer token"
        )

    token = authorization.split(" ", 1)[1].strip()

    if not token:
        raise HTTPException(
            status_code=401,
            detail="Bearer token is empty"
        )

    try:
        signing_key = jwks_client.get_signing_key_from_jwt(
            token
        )

        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            issuer=KEYCLOAK_ISSUER_URL,
            audience=KEYCLOAK_CLIENT_ID,
            options={
                "require": ["exp", "iat", "iss", "sub", "aud"],
                "verify_signature": True,
                "verify_exp": True,
                "verify_iss": True,
                "verify_aud": True
            }
        )

        return payload

    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=401,
            detail="Token has expired"
        )

    except jwt.InvalidAudienceError:
        raise HTTPException(
            status_code=401,
            detail="Invalid token audience"
        )

    except jwt.InvalidIssuerError:
        raise HTTPException(
            status_code=401,
            detail="Invalid token issuer"
        )

    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=401,
            detail="Invalid JWT token"
        )

    except Exception:
        raise HTTPException(
            status_code=401,
            detail="Token verification failed"
        )


# ============================================================
# 5. MACHINE LEARNING MODEL
# ============================================================

def train_ml_model():
    """
    Membuat dataset sintetis untuk pengujian model.
    Model menggunakan Logistic Regression.
    """

    X, y = make_classification(
        n_samples=2000,
        n_features=5,
        n_informative=4,
        n_redundant=0,
        n_classes=2,
        weights=[0.65, 0.35],
        random_state=42
    )

    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=0.2,
        random_state=42,
        stratify=y
    )

    model = LogisticRegression(
        max_iter=1000,
        random_state=42
    )

    model.fit(X_train, y_train)

    accuracy = model.score(X_test, y_test)

    return model, accuracy


ml_model, model_accuracy = train_ml_model()


# ============================================================
# 6. REQUEST MODEL
# ============================================================

class PredictionRequest(BaseModel):
    age: int = Field(ge=18, le=100)
    balance: float = Field(ge=0)
    tenure: int = Field(ge=0, le=50)
    credit_score: int = Field(ge=300, le=900)
    active_member: int = Field(ge=0, le=1)


# ============================================================
# 7. HEALTH CHECK ENDPOINT
# ============================================================

@app.get("/health")
def health_check():
    """
    Memeriksa status aplikasi dan model Machine Learning.
    Endpoint ini tidak memerlukan JWT.
    """

    return {
        "status": "healthy",
        "project": PROJECT_NAME,
        "service": "FastAPI Backend",
        "model": "Logistic Regression",
        "model_accuracy": round(float(model_accuracy), 4),
        "timestamp": datetime.now(timezone.utc).isoformat()
    }


# ============================================================
# 8. DATABASE HEALTH CHECK
# ============================================================

@app.get("/health/database")
def database_health_check():
    """
    Memeriksa koneksi PostgreSQL Primary dan Replica.
    """

    results: dict[str, Any] = {}

    for name, host, port in [
        ("primary", PRIMARY_HOST, PRIMARY_PORT),
        ("replica", REPLICA_HOST, REPLICA_PORT)
    ]:

        connection = None

        try:
            connection = get_database_connection(host, port)

            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()

            results[name] = "connected"

        except HTTPException:
            results[name] = "disconnected"

        except Exception:
            results[name] = "disconnected"

        finally:
            if connection is not None:
                connection.close()

    all_connected = all(
        status == "connected"
        for status in results.values()
    )

    return {
        "status": "healthy" if all_connected else "degraded",
        "databases": results
    }


# ============================================================
# 9. MACHINE LEARNING PREDICTION ENDPOINT
# ============================================================

@app.post("/predict")
def predict(
    request: PredictionRequest,
    user: dict = Depends(verify_token)
):
    """
    Melakukan prediksi menggunakan model Machine Learning.

    Alur:
    1. Memvalidasi JWT.
    2. Mengambil data input.
    3. Menjalankan model Logistic Regression.
    4. Menyimpan hasil ke PostgreSQL Primary.
    5. Mengembalikan hasil prediksi.
    """

    user_sub = user["sub"]

    input_data = request.model_dump()

    features = np.array([[
        request.age,
        request.balance,
        request.tenure,
        request.credit_score,
        request.active_member
    ]], dtype=float)

    prediction_result = int(
        ml_model.predict(features)[0]
    )

    probabilities = ml_model.predict_proba(features)[0]

    confidence = float(
        probabilities[prediction_result]
    )

    prediction_label = (
        "high_risk"
        if prediction_result == 1
        else "low_risk"
    )

    connection = get_primary_connection()

    try:
        with connection.cursor() as cursor:

            cursor.execute(
                """
                INSERT INTO public.inference_history
                (
                    user_sub,
                    input_data,
                    prediction,
                    confidence
                )
                VALUES (%s, %s, %s, %s)
                RETURNING id, created_at
                """,
                (
                    user_sub,
                    Json(input_data),
                    prediction_label,
                    confidence
                )
            )

            saved_record = cursor.fetchone()

        connection.commit()

        return {
            "status": "success",
            "message": "Prediction completed and saved",
            "prediction_id": saved_record[0],
            "user_sub": user_sub,
            "prediction": prediction_label,
            "confidence": round(confidence, 4),
            "created_at": saved_record[1].isoformat()
        }

    except psycopg2.Error as error:
        connection.rollback()

        raise HTTPException(
            status_code=500,
            detail=f"Failed to save prediction: {str(error)}"
        )

    finally:
        connection.close()


# ============================================================
# 10. INFERENCE HISTORY ENDPOINT
# ============================================================

@app.get("/history")
def get_history(
    limit: int = Query(default=10, ge=1, le=100),
    user: dict = Depends(verify_token)
):
    """
    Mengambil riwayat inference dari PostgreSQL Replica.

    Data hanya ditampilkan untuk user yang memiliki
    sub yang sama dengan JWT yang telah divalidasi.
    """

    user_sub = user["sub"]

    connection = get_replica_connection()

    try:
        with connection.cursor(
            cursor_factory=RealDictCursor
        ) as cursor:

            cursor.execute(
                """
                SELECT
                    id,
                    user_sub,
                    input_data,
                    prediction,
                    confidence,
                    created_at
                FROM public.inference_history
                WHERE user_sub = %s
                ORDER BY created_at DESC
                LIMIT %s
                """,
                (user_sub, limit)
            )

            records = cursor.fetchall()

        return {
            "status": "success",
            "source": "postgres-replica",
            "total": len(records),
            "data": [
                {
                    **record,
                    "created_at": record["created_at"].isoformat()
                }
                for record in records
            ]
        }

    except psycopg2.Error as error:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve history: {str(error)}"
        )

    finally:
        connection.close()


# ============================================================
# 11. ROOT ENDPOINT
# ============================================================

@app.get("/")
def root():
    return {
        "project": PROJECT_NAME,
        "message": "UTS SBDT Backend API is running",
        "documentation": "/docs",
        "health": "/health"
    }
