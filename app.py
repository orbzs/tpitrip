from fastapi import *
from fastapi.responses import FileResponse

from typing import Annotated, Optional
from fastapi import  Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles

from datetime import datetime, timedelta, timezone
from datetime import date as Date
import jwt
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jwt.exceptions import InvalidTokenError
from pwdlib import PasswordHash
from pydantic import BaseModel, EmailStr, Field
from datetime import date as Date

import random
import httpx

import os
from dotenv import load_dotenv

load_dotenv()

# TapPay
TAPPAY_PARTNER_KEY = os.getenv("TAPPAY_PARTNER_KEY")
TAPPAY_MERCHANT_ID = os.getenv("TAPPAY_MERCHANT_ID")
TAPPAY_ENV = os.getenv("TAPPAY_ENV", "sandbox")

TAPPAY_PAY_BY_PRIME_URL = (
    "https://sandbox.tappaysdk.com/tpc/payment/pay-by-prime"
    if TAPPAY_ENV == "sandbox"
    else "https://prod.tappaysdk.com/tpc/payment/pay-by-prime"
)

# JWT
SECRET_KEY = os.getenv("JWT_SECRET_KEY")
ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_DAYS = int(os.getenv("ACCESS_TOKEN_EXPIRE_DAYS", "7"))



def gen_order_number() -> str:
    ts = datetime.now().strftime("%Y%m%d%H%M%S")
    rnd = f"{random.randint(0, 999999):06d}"
    return ts + rnd



class SignUpIn(BaseModel):
    name: str = Field(..., min_length=1)
    email: EmailStr
    password: str

class SignIn(BaseModel):
    email: EmailStr
    password: str  = Field(..., min_length=6)

class TokenResponse(BaseModel):
    token: str

class UserPublic(BaseModel):
    id: int
    name: str
    email: EmailStr

class BookingCreate(BaseModel):
    attractionId: int = Field(..., gt=0)
    date: Date
    time: str
    price: int = Field(..., ge=0)

# 6-3
class OrderAttraction(BaseModel):
    id: int 
    name: str
    address: str
    image: str

class OrderTrip(BaseModel):
    attraction: OrderAttraction
    date: Date
    time: str

class OrderContact(BaseModel):
    name: str = Field(..., min_length=1)
    email: EmailStr
    phone: str = Field(..., pattern=r"^09\d{8}$")

class OrderInfo(BaseModel):
    price: int = Field(..., ge=0)
    trip: OrderTrip
    contact: OrderContact

class OrderCreateRequest(BaseModel):
    prime: str = Field(..., min_length=1)
    order: OrderInfo


password_hasher = PasswordHash.recommended()
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")


app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")


import mysql.connector
from mysql.connector import pooling
from mysql.connector import Error

dbconfig = {
    "host": os.getenv("MYSQL_HOST", "localhost"),
    "user": os.getenv("MYSQL_USER"),
    "password": os.getenv("MYSQL_PASSWORD"),
    "database": os.getenv("MYSQL_DATABASE"),
}



cnxpool = mysql.connector.pooling.MySQLConnectionPool(
    pool_name="mypool",
    pool_size=int(os.getenv("MYSQL_POOL_SIZE", "10")),
    pool_reset_session=True,
    **dbconfig
)



# Static Pages (Never Modify Code in this Block)
@app.get("/", include_in_schema=False)
async def index(request: Request):
    return FileResponse("./static/index.html", media_type="text/html")
@app.get("/attraction/{id}", include_in_schema=False)
async def attraction(request: Request, id: int):
    return FileResponse("./static/attraction.html", media_type="text/html")
@app.get("/booking", include_in_schema=False)
async def booking(request: Request):
    return FileResponse("./static/booking.html", media_type="text/html")
@app.get("/thankyou", include_in_schema=False)
async def thankyou(request: Request):
    return FileResponse("./static/thankyou.html", media_type="text/html")


def hash_password(plain_password: str) -> str:
    return password_hasher.hash(plain_password)

def verify_password(plain_password: str, password_hash: str) -> bool:
    return password_hasher.verify(plain_password, password_hash)

def db_get_user_by_email(email: str):
    conn = cnxpool.get_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        sql = """
            SELECT id, name, email, password_hash
            FROM member
            WHERE email = %s
        """
        cursor.execute(sql, (email,))
        user = cursor.fetchone()
        return user
    finally:
        cursor.close()
        conn.close()

def db_get_user_by_id(user_id: int):
    conn = cnxpool.get_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        sql = """
            SELECT id, name, email
            FROM member
            WHERE id = %s
        """
        cursor.execute(sql, (user_id,))
        user = cursor.fetchone()
        return user
    finally:
        cursor.close()
        conn.close()

def db_create_user(name: str, email: str, password_hash: str):
    conn = cnxpool.get_connection()
    try:
        cursor = conn.cursor()
        sql = """
            INSERT INTO member (name, email, password_hash)
            VALUES (%s, %s, %s)
        """
        cursor.execute(sql, (name, email, password_hash))
        conn.commit()
    finally:
        cursor.close()
        conn.close()

# 5-1
def db_get_booking_by_member_id(member_id: int):
    conn = cnxpool.get_connection()
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        sql = """
            SELECT
                b.attraction_id,
                b.date,
                b.time,
                b.price,
                a.name AS attraction_name,
                a.address AS attraction_address,
                (
                    SELECT i.image_url
                    FROM images i
                    WHERE i.attraction_id = a.id
                    ORDER BY i.id ASC
                    LIMIT 1
                ) AS attraction_image
            FROM booking b
            JOIN attractions a ON a.id = b.attraction_id
            WHERE b.member_id = %s
            LIMIT 1
        """
        cursor.execute(sql, (member_id,))
        return cursor.fetchone()
    finally:
        if cursor: cursor.close()
        conn.close()

def db_upsert_booking(member_id: int, attraction_id: int, date_value, time_value: str, price: int):
    conn = cnxpool.get_connection()
    cursor = None
    try:
        cursor = conn.cursor()
        sql = """
            INSERT INTO booking (member_id, attraction_id, date, time, price)
            VALUES (%s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                attraction_id = VALUES(attraction_id),
                date = VALUES(date),
                time = VALUES(time),
                price = VALUES(price)
        """
        cursor.execute(sql, (member_id, attraction_id, date_value, time_value, price))
        conn.commit()
    finally:
        if cursor: cursor.close()
        conn.close()


def db_delete_booking(member_id: int) -> int:
    conn = cnxpool.get_connection()
    cursor = None
    try:
        cursor = conn.cursor()
        sql = "DELETE FROM booking WHERE member_id = %s"
        cursor.execute(sql, (member_id,))
        conn.commit()
        return cursor.rowcount
    finally:
        if cursor: cursor.close()
        conn.close()


def db_attraction_exists(attraction_id: int) -> bool:
    conn = cnxpool.get_connection()
    cursor = None
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM attractions WHERE id=%s LIMIT 1", (attraction_id,))
        return cursor.fetchone() is not None
    finally:
        if cursor: cursor.close()
        conn.close()


def create_access_token(*, user_id: int, expires_delta: Optional[timedelta] = None):
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(days=ACCESS_TOKEN_EXPIRE_DAYS))
    payload = {
        "sub": str(user_id),
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

def decode_token(token: str):
    payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    sub = payload.get("sub")
    if not sub:
        raise ValueError("Missing sub")
    return int(sub)


def get_bearer_token_from_header(request: Request):
    auth = request.headers.get("Authorization")
    if not auth:
        return None
    prefix = "Bearer "
    if not auth.startswith(prefix):
        return None
    return auth[len(prefix):].strip() or None

async def get_current_user_optional(request: Request):
    token = get_bearer_token_from_header(request)
    if not token:
        return None

    try:
        user_id = decode_token(token)
    except (InvalidTokenError, ValueError):
        return None

    user = db_get_user_by_id(user_id)
    return user

# 6-3
import json

async def tappay_pay_by_prime(prime: str, amount: int, details: str, cardholder: dict):
    if not TAPPAY_PARTNER_KEY or not TAPPAY_MERCHANT_ID:
        raise ValueError("TapPay key not configured")

    payload = {
        "partner_key": TAPPAY_PARTNER_KEY,
        "prime": prime,
        "amount": amount,
        "merchant_id": TAPPAY_MERCHANT_ID,
        "details": details,
        "cardholder": cardholder
    }

    headers = {
        "content-type": "application/json",
        "x-api-key": TAPPAY_PARTNER_KEY
    }

    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.post(TAPPAY_PAY_BY_PRIME_URL, headers=headers, json=payload)
        data = r.json()
        return r.status_code, data


def db_insert_order(
    member_id: int,
    order_number: str,
    price: int,
    attraction_id: int,
    attraction_name: str,
    attraction_address: str,
    attraction_image: str,
    trip_date,
    trip_time: str,
    contact_name: str,
    contact_email: str,
    contact_phone: str,
    status: int = 0,
):
    conn = cnxpool.get_connection()
    cursor = None
    try:
        cursor = conn.cursor()
        sql = """
            INSERT INTO orders
            (order_number, member_id, price,
             attraction_id, attraction_name, attraction_address, attraction_image,
             trip_date, trip_time,
             contact_name, contact_email, contact_phone,
             status)
            VALUES
            (%s, %s, %s,
             %s, %s, %s, %s,
             %s, %s,
             %s, %s, %s,
             %s)
        """
        cursor.execute(sql, (
            order_number, member_id, price,
            attraction_id, attraction_name, attraction_address, attraction_image,
            trip_date, trip_time,
            contact_name, contact_email, contact_phone,
            status
        ))
        conn.commit()
    finally:
        if cursor: cursor.close()
        conn.close()

def db_update_order_status(order_number: str, status: int):
    conn = cnxpool.get_connection()
    cursor = None
    try:
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE orders SET status=%s WHERE order_number=%s",
            (status, order_number)
        )
        conn.commit()
    finally:
        if cursor: cursor.close()
        conn.close()

def db_insert_payment(
    order_number: str,
    status: int,
    message: str,
    rec_trade_id: Optional[str] = None,
    auth_code: Optional[str] = None,
    bank_transaction_id: Optional[str] = None,
    raw_response = None
):
    conn = cnxpool.get_connection()
    cursor = None
    try:
        cursor = conn.cursor()
        sql = """
            INSERT INTO payments
            (order_number, status, message, rec_trade_id, auth_code, bank_transaction_id, raw_response)
            VALUES
            (%s, %s, %s, %s, %s, %s, %s)
        """
        cursor.execute(sql, (
            order_number,
            status,
            message,
            rec_trade_id,
            auth_code,
            bank_transaction_id,
            raw_response
        ))
        conn.commit()
    finally:
        if cursor: cursor.close()
        conn.close()

def db_get_order_by_number(member_id: int, order_number: str):
    conn = cnxpool.get_connection()
    cursor = None
    try:
        cursor = conn.cursor(dictionary=True)
        sql = """
            SELECT
              order_number, price,
              attraction_id, attraction_name, attraction_address, attraction_image,
              trip_date, trip_time,
              contact_name, contact_email, contact_phone,
              status
            FROM orders
            WHERE member_id=%s AND order_number=%s
            LIMIT 1
        """
        cursor.execute(sql, (member_id, order_number))
        return cursor.fetchone()
    finally:
        if cursor: cursor.close()
        conn.close()


@app.post("/api/user")
async def sign_up(payload: SignUpIn):
    try:
        if db_get_user_by_email(payload.email):
            raise HTTPException(status_code=400, detail="Email address already in use")

        pwd_hash = hash_password(payload.password)
        db_create_user(payload.name, payload.email, pwd_hash)
        return {"ok": True}

    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Internal Server Error")


@app.put("/api/user/auth")
async def sign_in(payload: SignIn):
    try:
        user = db_get_user_by_email(payload.email)
        if not user:
            raise HTTPException(status_code=400, detail="Incorrect email or password")

        if not verify_password(payload.password, user["password_hash"]):
            raise HTTPException(status_code=400, detail="Incorrect email or password")

        token = create_access_token(user_id=user["id"], expires_delta=timedelta(days=7))
        return {"token": token}
    
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Internal Server Error")


@app.get("/api/user/auth")
async def get_auth(
    current_user: Annotated[Optional[dict], Depends(get_current_user_optional)]
):
    try:
        if not current_user:
            return {"data": None}

        return {
            "data": {
                "id": current_user["id"],
                "name": current_user["name"],
                "email": current_user["email"],
            }
        }

    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=500, detail="Internal Server Error")


# attractions query
@app.get("/api/attractions")
async def searchquery(
    page: Annotated[int, Query(ge=0)] = 0,
    category: Annotated[str | None, Query()] = None,
    keyword: Annotated[str | None, Query()] = None
    ):
    try:
        con = cnxpool.get_connection()
    except Exception:
        raise HTTPException(status_code=500, detail="Internal Server Error")

    try:
        cursor = con.cursor(dictionary=True)

        pageStart = page * 8

        sql = "SELECT * FROM attractions WHERE 1=1"
        params = []

        if category:
            sql += " AND category = %s"
            params.append(category)

        if keyword:
            sql += " AND (mrt = %s OR name LIKE %s)"
            params.extend([keyword, "%" + keyword + "%"])

        sql += " LIMIT 8 OFFSET %s"
        params.append(pageStart)

        cursor.execute(sql, params)
        result = cursor.fetchall()

        if not result:
            return {
                "nextPage": None,
                "data": result
                }

        # if page > 0 and len(result) == 0:
        #     raise HTTPException(status_code=500, detail="Page number out of range")
        # if category and len(result) == 0:
        #     raise HTTPException(status_code=500, detail="Invalid category value")
        # if keyword and len(result) == 0:
        #     raise HTTPException(status_code=500, detail=f"No results found matching '{keyword}'")

        id_list = [item["id"] for item in result]
        

        placeholders = ', '.join(['%s'] * len(id_list))
        sql_img = f"""
            SELECT images.attraction_id, images.image_url
            FROM images
            WHERE images.attraction_id IN ({placeholders});
        """
        cursor.execute(sql_img, tuple(id_list))
        result_img = cursor.fetchall()

        urlMap = {}
        for item in result_img:
            if item["attraction_id"] not in urlMap:
                urlMap[item["attraction_id"]] = []
            urlMap[item["attraction_id"]].append(item["image_url"])

        for item in result:
            item["images"] = urlMap.get(item["id"],[])

        nextPage = page + 1 if len(result) == 8 else None

        return {
            "nextPage": nextPage,
            "data": result
        }

    # except HTTPException as e:
    #     raise e

    except Exception:
        raise HTTPException(status_code=500, detail="Internal Server Error")
    
    finally:
        if cursor: cursor.close()
        if con and con.is_connected(): con.close()


# attraction id
@app.get("/api/attraction/{attractionId}")
async def searchid(attractionId: int):
    try:
        con = cnxpool.get_connection()
    except Exception:
        raise HTTPException(status_code=500, detail="Database connection error")
    
    try:
        cursor = con.cursor(dictionary=True)
        cursor.execute("""
                    SELECT * FROM attractions WHERE id=%s
                    """, (attractionId,))
        result = cursor.fetchone()

        if not result:
            return {"data": result}

        cursor.execute("""
                    SELECT images.image_url
                    FROM attractions
                    JOIN images on images.attraction_id = attractions.id
                    WHERE attractions.id = %s;
                    """, (attractionId,))
        result_img = cursor.fetchall()
        
        imgurl_list = []
        for url in result_img:
            imgurl_list.append(url["image_url"])
        result["image"]=imgurl_list

        return {"data": result}

    except Exception:
        raise HTTPException(status_code=500, detail="Internal Server Error")

    finally:
        cursor.close()
        con.close()

# categories
@app.get("/api/categories")
async def categories():
    try:
        con = cnxpool.get_connection()
    except Exception:
        raise HTTPException(status_code=500, detail="Database connection error")
    
    try:
        cursor = con.cursor(dictionary=True)
        cursor.execute("""
                        SELECT DISTINCT category
                        FROM attractions;
                        """,)
        result = cursor.fetchall()

        result_list = []
        for item in result:
            result_list.append(item["category"])
        return {"data": result_list}
    except Exception:
        raise HTTPException(status_code=500, detail="Internal Server Error")
    finally:
        cursor.close()
        con.close()

# mrt order
@app.get("/api/mrts")
async def mrts():
    try:
        con = cnxpool.get_connection()
    except Exception:
        raise HTTPException(status_code=500, detail="Database connection error")
    
    try:
        cursor = con.cursor(dictionary=True)
        cursor.execute("""
                    SELECT mrt
                    FROM (
                        SELECT mrt, COUNT(*) AS mrt_count
                        FROM attractions
                        GROUP BY mrt)
                    AS mrt_only
                    ORDER BY mrt_count DESC;
                    """,)
        result = cursor.fetchall()

        result_list = []
        for item in result:
            result_list.append(item["mrt"])
        return {"data": result_list}
    except Exception:
        raise HTTPException(status_code=500, detail="Internal Server Error")
    finally:
        cursor.close()
        con.close()

# booking
@app.get("/api/booking")
async def get_booking(
    current_user: Annotated[Optional[dict], Depends(get_current_user_optional)]
):
    if not current_user:
        raise HTTPException(status_code=403, detail="未登入系統，拒絕存取")

    row = db_get_booking_by_member_id(current_user["id"])
    if not row:
        return {"data": None}

    return {
        "data": {
            "attraction": {
                "id": row["attraction_id"],
                "name": row["attraction_name"],
                "address": row["attraction_address"],
                "image": row["attraction_image"],
            },
            "date": row["date"].isoformat() if row["date"] else None,
            "time": row["time"],
            "price": row["price"],
        }
    }

@app.post("/api/booking")
async def create_or_replace_booking(
    payload: BookingCreate,
    current_user: Annotated[Optional[dict], Depends(get_current_user_optional)]
):
    if not current_user:
        raise HTTPException(status_code=403, detail="未登入系統，拒絕存取")

    if payload.date < Date.today():
        raise HTTPException(status_code=400, detail="不可選擇過去日期")

    if payload.time not in ("morning", "afternoon"):
        raise HTTPException(status_code=400, detail="預定時間欄位不正確")

    if not db_attraction_exists(payload.attractionId):
        raise HTTPException(status_code=400, detail="景點不存在")

    try:
        db_upsert_booking(
            member_id=current_user["id"],
            attraction_id=payload.attractionId,
            date_value=payload.date,
            time_value=payload.time,
            price=payload.price,
        )
        return {"ok": True}
    except Exception:
        raise HTTPException(status_code=400, detail="建立失敗")

@app.delete("/api/booking")
async def delete_booking(
    current_user: Annotated[Optional[dict], Depends(get_current_user_optional)]
):
    if not current_user:
        raise HTTPException(status_code=403, detail="未登入系統，拒絕存取")

    db_delete_booking(current_user["id"])
    return {"ok": True}

@app.post("/api/orders")
async def create_order_and_pay(
    payload: OrderCreateRequest,
    current_user: Annotated[Optional[dict], Depends(get_current_user_optional)]
):
    if not current_user:
        raise HTTPException(status_code=403, detail="未登入系統，拒絕存取")

    # data from db
    booking_row = db_get_booking_by_member_id(current_user["id"])
    if not booking_row:
        raise HTTPException(status_code=400, detail="沒有預定行程")

    
    order_number = gen_order_number()
    price = booking_row["price"]

    trip_date = booking_row["date"]
    trip_time = booking_row["time"]

    attraction_id = booking_row["attraction_id"]
    attraction_name = booking_row["attraction_name"]
    attraction_address = booking_row["attraction_address"]
    attraction_image = booking_row["attraction_image"]

    contact_name = payload.order.contact.name
    contact_email = str(payload.order.contact.email)
    contact_phone = payload.order.contact.phone

    # new unpaid order
    try:
        db_insert_order(
            member_id=current_user["id"],
            order_number=order_number,
            price=price,
            attraction_id=attraction_id,
            attraction_name=attraction_name,
            attraction_address=attraction_address,
            attraction_image=attraction_image,
            trip_date=trip_date,
            trip_time=trip_time,
            contact_name=contact_name,
            contact_email=contact_email,
            contact_phone=contact_phone,
            status=0
        )
    except Exception:
        raise HTTPException(status_code=500, detail="建立訂單失敗")

    # TapPay
    tappay_status = 1
    tappay_msg = "付款失敗"
    raw = None
    rec_trade_id = None
    auth_code = None
    bank_transaction_id = None

    try:
        http_status, resp = await tappay_pay_by_prime(
            prime=payload.prime,
            amount=price,
            details=f"Taipei Day Trip Order {order_number}",
            cardholder={
                "phone_number": contact_phone,
                "name": contact_name,
                "email": contact_email
            }
        )
        raw = json.dumps(resp, ensure_ascii=False)

        # TapPay success, status == 0
        tappay_status = int(resp.get("status", 1))
        tappay_msg = resp.get("msg") or ("付款成功" if tappay_status == 0 else "付款失敗")

        rec_trade_id = resp.get("rec_trade_id")
        auth_code = (resp.get("auth_code") or None)
        bank_transaction_id = (resp.get("bank_transaction_id") or None)

    except Exception as e:
        raw = json.dumps({"error": str(e)}, ensure_ascii=False)

    try:
        db_insert_payment(
            order_number=order_number,
            status=tappay_status,
            message=tappay_msg,
            rec_trade_id=rec_trade_id,
            auth_code=auth_code,
            bank_transaction_id=bank_transaction_id,
            raw_response=raw
        )
    except Exception:
        raise HTTPException(status_code=500, detail="付款紀錄寫入失敗")

    # order status
    try:
        if tappay_status == 0:
            db_update_order_status(order_number, 1)
            db_delete_booking(current_user["id"])
            return {
                "data": {
                    "number": order_number,
                    "payment": {
                        "status": 0,
                        "message": "付款成功"
                    }
                }
            }
        else:
            db_update_order_status(order_number, 0)
            return {
                "data": {
                    "number": order_number,
                    "payment": {
                        "status": tappay_status,
                        "message": "付款失敗"
                    }
                }
            }
    except Exception:
        raise HTTPException(status_code=500, detail="訂單狀態更新失敗")

@app.get("/api/order/{orderNumber}")
async def get_order(
    orderNumber: str,
    current_user: Annotated[Optional[dict], Depends(get_current_user_optional)]
):
    if not current_user:
        raise HTTPException(status_code=403, detail="未登入系統，拒絕存取")

    row = db_get_order_by_number(current_user["id"], orderNumber)
    if not row:
        raise HTTPException(status_code=400, detail="查無此訂單")

    return {
        "data": {
            "number": row["order_number"],
            "price": row["price"],
            "trip": {
                "attraction": {
                    "id": row["attraction_id"],
                    "name": row["attraction_name"],
                    "address": row["attraction_address"],
                    "image": row["attraction_image"],
                },
                "date": row["trip_date"].isoformat() if row["trip_date"] else None,
                "time": row["trip_time"],
            },
            "contact": {
                "name": row["contact_name"],
                "email": row["contact_email"],
                "phone": row["contact_phone"],
            },
            "status": row["status"]
        }
    }


# error handle
@app.exception_handler(HTTPException)
async def exception_handler(request:Request, exc:HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": True, 
            "message": exc.detail
            },
    )

@app.exception_handler(RequestValidationError)
async def exception_handler(request:Request, exc:RequestValidationError):  
    # print(exc.errors()) 
    return JSONResponse(
       status_code=400,
        content={
            "error": True,
            "message": exc.errors()[0].get("msg")
        }
    )