import time
import json
from datetime import datetime
import requests
import hashlib
from datetime import timezone, timedelta
import dotenv
import os
import logging

dotenv.load_dotenv()

headers = {
    "user-agent": "Dart/3.9 (dart:io)",
    "app-version-name": "1.5.7",
    "device-inf": os.getenv("device-inf"),
    "accept-language": "vi",
    "accept-encoding": "gzip",
    "device-id": os.getenv("device-id"),
    "host": "vh.vinhomes.vn",
    "content-type": "application/json;",
    "x-vinhome-token": os.getenv("x-vinhome-token"),
    "Cookie": os.getenv("cookie"),
}

# setup log to file with logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[logging.FileHandler("app.log"), logging.StreamHandler()],
)
logger = logging.getLogger(__name__)


def cs(items=None):
    """
    Synchronous version of cs function.
    """
    result = 0

    if items is not None:
        for item in items:
            result += item

    secret_suffix = "tqVtg9GqwUiKbHqkSG4BpMyXPu3BbpUHmzOqgEQa1KYJZ1Ckv8@@@"
    final_string = str(result) + secret_suffix
    encoded_bytes = final_string.encode("utf-8")
    sha256_hash = hashlib.sha256(encoded_bytes)

    return sha256_hash.hexdigest()


def milisecond_to_date(milisecond):
    # GMT+7

    dt = datetime.fromtimestamp(milisecond / 1000.0, tz=timezone(timedelta(hours=7)))
    return dt.strftime("%d/%m/%Y %H:%M:%S")


def date_to_milisecond(date):
    # GMT+0
    dt = datetime.strptime(date, "%d/%m/%Y %H:%M:%S")
    return int(dt.timestamp() * 1000)


def doLogin(username, password):
    url = "https://vh.vinhomes.vn/api/vhr/iam/v0/security/oauth-login"
    payload = {
        "username": username,
        "password": password,
    }
    response = requests.request("POST", url, headers=headers, json=payload)
    return response.json()


def refreshToken(refresh_token):
    url = "https://vh.vinhomes.vn/api/vhr/iam/v0/security/refresh-token"
    payload = {
        "refreshToken": refresh_token,
    }
    response = requests.request("POST", url, headers=headers, json=payload)
    return response.json()


def save_session(session_data):
    """
    Save session data to session.json file
    """
    try:
        with open("session.json", "w") as f:
            json.dump(session_data, f, indent=2)
        logger.info("Session saved successfully")
    except Exception as e:
        logger.error(f"Error saving session: {e}")


def load_session():
    """
    Load session data from session.json file
    Returns None if file doesn't exist or is invalid
    """
    try:
        if os.path.exists("session.json"):
            with open("session.json", "r") as f:
                session = json.load(f)
            logger.info("Session loaded successfully")
            return session
        else:
            logger.info("No session file found")
            return None
    except Exception as e:
        logger.error(f"Error loading session: {e}")
        return None


def is_token_expired(login_time_str):
    """
    Check if the access token is expired (24 hour validity)
    login_time_str: ISO format datetime string
    """
    try:
        login_time = datetime.fromisoformat(login_time_str)
        current_time = datetime.now()
        time_diff = current_time - login_time.replace(tzinfo=None)

        # Token expires after 24 hours
        if time_diff.total_seconds() > 24 * 60 * 60:
            logger.info(f"Token expired. Last login: {login_time_str}")
            return True
        else:
            remaining_hours = (24 * 60 * 60 - time_diff.total_seconds()) / 3600
            logger.info(f"Token still valid. Remaining: {remaining_hours:.2f} hours")
            return False
    except Exception as e:
        logger.error(f"Error checking token expiration: {e}")
        return True  # Assume expired on error


def update_auth_header(access_token):
    """
    Update the global headers with the access token
    """
    global headers
    headers["authorization"] = f"Bearer {access_token}"
    logger.info("Authorization header updated")


def ensure_valid_token():
    """
    Ensure a valid access token exists
    - Load existing session if available
    - Check if token is expired
    - Refresh token if needed
    - Perform fresh login if no session or refresh fails
    Returns session data with valid access token
    """
    session = load_session()

    # Check if we have a valid session
    if (
        session
        and "accessToken" in session
        and "refreshToken" in session
        and "loginTime" in session
    ):
        # Check if token is expired
        if not is_token_expired(session["loginTime"]):
            # Token is still valid
            update_auth_header(session["accessToken"])
            return session
        else:
            # Try to refresh the token
            logger.info("Token expired, attempting to refresh...")
            try:
                refresh_response = refreshToken(session["refreshToken"])

                if (
                    refresh_response.get("status") == "OK"
                    and "data" in refresh_response
                ):
                    logger.info("Token refreshed successfully")
                    new_session = {
                        "accessToken": refresh_response["data"]["accessToken"],
                        "refreshToken": refresh_response["data"]["refreshToken"],
                        "loginTime": datetime.now().isoformat(),
                    }
                    save_session(new_session)
                    update_auth_header(new_session["accessToken"])
                    return new_session
                else:
                    logger.warning(f"Token refresh failed: {refresh_response}")
            except Exception as e:
                logger.error(f"Error during token refresh: {e}")

    # No valid session or refresh failed - perform fresh login
    logger.info("Performing fresh login...")
    username = os.getenv("username")
    password = os.getenv("password")

    if not username or not password:
        logger.error("Username or password not found in .env file")
        raise Exception(
            "Missing credentials in .env file. Please add 'username' and 'password'"
        )

    try:
        login_response = doLogin(username, password)

        if login_response.get("code") == "200" and "data" in login_response:
            logger.info("Login successful")
            new_session = {
                "accessToken": login_response["data"]["accessToken"],
                "refreshToken": login_response["data"]["refreshToken"],
                "loginTime": datetime.now().isoformat(),
            }
            save_session(new_session)
            update_auth_header(new_session["accessToken"])
            return new_session
        else:
            logger.error(f"Login failed: {login_response}")
            raise Exception(f"Login failed: {login_response}")
    except Exception as e:
        logger.error(f"Error during login: {e}")
        raise


def should_refresh_token():
    """
    Check if we should refresh the token based on time elapsed
    Refresh if more than 20 hours have passed since last login
    """
    session = load_session()
    if not session or "loginTime" not in session:
        return False

    try:
        login_time = datetime.fromisoformat(session["loginTime"])
        current_time = datetime.now()
        time_diff = current_time - login_time.replace(tzinfo=None)

        # Refresh token if more than 20 hours have passed (before 24h expiry)
        if time_diff.total_seconds() > 20 * 60 * 60:
            logger.info(
                f"Token refresh recommended. Last login: {session['loginTime']}"
            )
            return True
        return False
    except Exception as e:
        logger.error(f"Error checking refresh time: {e}")
        return False


def getUtilityBookingTime(utilityId, bookingDate):
    url = f"https://vh.vinhomes.vn/api/vhr/utility/v0/utility/{utilityId}/booking-time"
    params = {
        "bookingDate": bookingDate,
    }
    payload = {}
    response = requests.request(
        "GET", url, headers=headers, params=params, data=payload
    )
    return response.json()


def selectUtilityClassifies(utilityId, timeConstraintId, monthlyTicket, fromTime):
    url = f"https://vh.vinhomes.vn/api/vhr/utility/v0/utility/{utilityId}/classifies"
    params = {
        "timeConstraintId": timeConstraintId,
        "monthlyTicket": monthlyTicket,
        "fromTime": fromTime,
    }
    payload = {}
    response = requests.request(
        "GET", url, headers=headers, params=params, data=payload
    )
    return response.json()


def selectUtilityPlace(
    utilityId, classifyId, fromTime, timeConstraintId, monthlyTicket=False
):
    url = f"https://vh.vinhomes.vn/api/vhr/utility/v0/utility/{utilityId}/places"
    params = {
        "classifyId": classifyId,
        "fromTime": fromTime,
        "timeConstraintId": timeConstraintId,
        "monthlyTicket": monthlyTicket,
    }
    payload = {}
    response = requests.request(
        "GET", url, headers=headers, params=params, data=payload
    )
    return response.json()


def viewTicketInfo(bookingDate, placeUtilityId, timeConstraintId):
    url = "https://vh.vinhomes.vn/api/vhr/utility/v0/utility/ticket-info"
    params = {
        "bookingDate": bookingDate,
        "placeUtilityId": placeUtilityId,
        "timeConstraintId": timeConstraintId,
    }
    payload = {}
    response = requests.request(
        "GET", url, headers=headers, params=params, data=payload
    )
    return response.json()


def doBooking(bookingDate, placeId, timeConstraintId, utilityId):
    url = "https://vh.vinhomes.vn/api/vhr/utility/v0/customer-utility/booking"

    payload = {
        "bookingRequests": [
            {
                "bookingDate": bookingDate,
                "placeId": placeId,
                "timeConstraintId": timeConstraintId,
                "utilityId": utilityId,
                "residentTicket": 4,
                "residentChildTicket": None,
                "guestTicket": None,
                "guestChildTicket": None,
            }
        ],
        "paymentMethod": None,
        "vinClubPoint": None,
        "deviceType": "ANDROID",
    }

    payload["cs"] = cs(
        [
            payload["bookingRequests"][0]["bookingDate"],
            payload["bookingRequests"][0]["placeId"],
            payload["bookingRequests"][0]["timeConstraintId"],
            payload["bookingRequests"][0]["utilityId"],
        ]
    )
    logging.info(payload)
    # print(json.dumps(payload, indent=4))
    # print(payload)
    # print(milisecond_to_date(payload["bookingRequests"][0]["bookingDate"]))

    response = requests.request("POST", url, headers=headers, json=payload)
    return response.json()


def workflow():
    # Check if we should refresh token (once per day check)
    if should_refresh_token():
        ensure_valid_token()
    bookingTimes = {
        512: "6h - 7h",
        513: "7h - 8h",
        514: "8h - 9h",
        515: "9h - 10h",
        516: "10h - 11h",
        517: "11h - 12h",
        518: "14h - 15h",
        519: "15h - 16h",
        520: "16h - 17h",
        521: "17h - 18h",
        522: "18h - 19h",
        523: "19h - 20h",
        524: "20h - 21h",
    }
    target_timeConstraintId = 524

    target_placeUtilityId = 452
    target_placeId = 567
    target_bookingDate = date_to_milisecond(os.getenv("date"))
    target_monthlyTicket = False
    target_utilityId = 67
    target_fromTime = 0
    booking_time = getUtilityBookingTime(target_utilityId, target_bookingDate)
    # print(len(booking_time["data"]))

    for timeConstraint in booking_time["data"]:
        if timeConstraint["id"] == target_timeConstraintId:
            target_fromTime = timeConstraint["fromTime"]
            break

    classify = selectUtilityClassifies(
        target_utilityId, target_timeConstraintId, target_monthlyTicket, target_fromTime
    )
    print(classify)
    classifyId = classify["data"][0]["id"]

    places = selectUtilityPlace(
        target_utilityId,
        classifyId,
        target_bookingDate,
        target_timeConstraintId,
        target_monthlyTicket,
    )
    print(places)
    target_placeId = places["data"][0]["id"]
    ticket_info = viewTicketInfo(
        target_bookingDate, target_placeUtilityId, target_timeConstraintId
    )
    print(ticket_info)

    booking = doBooking(
        target_bookingDate,
        target_placeId,
        target_timeConstraintId,
        target_utilityId,
    )
    logging.info(booking)


def wait_until_start_date():
    """
    Wait until the current time matches or exceeds timeStart from .env
    timeStart can be in format:
    - HH:MM:SS (time only, will trigger today or tomorrow)
    - DD/MM/YYYY HH:MM:SS (full datetime)
    """
    date_start_str = os.getenv("timeStart")
    if not date_start_str:
        logger.warning("timeStart not found in .env file, starting immediately")
        return

    try:
        # Check if timeStart is time-only format (HH:MM:SS)
        if len(date_start_str.split()) == 1 and date_start_str.count(":") == 2:
            # Time-only format
            target_time = datetime.strptime(date_start_str, "%H:%M:%S").time()
            current_datetime = datetime.now()

            # Combine today's date with target time
            date_start = datetime.combine(current_datetime.date(), target_time)

            # If target time has already passed today, set it for tomorrow
            if current_datetime.time() >= target_time:
                from datetime import timedelta

                date_start = date_start + timedelta(days=1)
                logger.info("Target time has passed today, scheduling for tomorrow")

            logger.info(
                f"Target start time: {date_start.strftime('%d/%m/%Y %H:%M:%S')}"
            )
        else:
            # Full datetime format
            date_start = datetime.strptime(date_start_str, "%d/%m/%Y %H:%M:%S")
            logger.info(
                f"Target start date: {date_start.strftime('%d/%m/%Y %H:%M:%S')}"
            )

        while True:
            current_date = datetime.now()

            if current_date >= date_start:
                logger.info(
                    f"Start date reached! Current date: {current_date.strftime('%d/%m/%Y %H:%M:%S')}"
                )
                break
            else:
                logger.info(
                    f"Waiting... Current date: {current_date.strftime('%d/%m/%Y %H:%M:%S')}"
                )
                time.sleep(1)  # Wait 1 second before checking again

    except ValueError as e:
        logger.error(
            f"Invalid timeStart format in .env: {date_start_str}. Expected format: HH:MM:SS or DD/MM/YYYY HH:MM:SS"
        )
        logger.error(f"Error: {e}")
        return


logging.info("=" * 100)
logging.info("Checking session and authenticating...")
# Check and refresh session on startup
try:
    ensure_valid_token()
    logging.info("Session check completed successfully")
except Exception as e:
    logging.error(f"Failed to authenticate: {e}")
    logging.error("Please check your credentials in .env file")
    exit(1)

logging.info("=" * 100)
wait_until_start_date()

# Run workflow continuously with dynamic sleep time
countdown = int(os.getenv("countdown", 60))
date_start_str = os.getenv("timeStart")

# Parse timeStart based on format
date_start = None
if date_start_str:
    try:
        # Check if time-only format (HH:MM:SS)
        if len(date_start_str.split()) == 1 and date_start_str.count(":") == 2:
            target_time = datetime.strptime(date_start_str, "%H:%M:%S").time()
            current_datetime = datetime.now()
            date_start = datetime.combine(current_datetime.date(), target_time)
            # If target time has passed today, set it for tomorrow
            if current_datetime.time() >= target_time:
                date_start = date_start + timedelta(days=1)
        else:
            # Full datetime format
            date_start = datetime.strptime(date_start_str, "%d/%m/%Y %H:%M:%S")
    except ValueError:
        logger.error(f"Invalid timeStart format: {date_start_str}")
        date_start = None

logger.info("Starting continuous registration loop")
logger.info("Fast mode (1s interval) when current time matches start time")
logger.info(f"Normal mode ({countdown}s interval) otherwise")

while True:
    try:
        current_date = datetime.now()

        # Check if current time matches the start time (same hour and minute)
        if date_start:
            # For time-only format, compare only time
            if len(date_start_str.split()) == 1:
                # Compare HH:MM only
                if current_date.strftime("%H:%M") == date_start.strftime("%H:%M"):
                    sleep_time = 1
                    mode = "FAST MODE"
                else:
                    sleep_time = countdown
                    mode = "NORMAL MODE"
            else:
                # For full datetime, compare date and time
                if current_date.strftime("%d/%m/%Y %H:%M") == date_start.strftime(
                    "%d/%m/%Y %H:%M"
                ):
                    sleep_time = 1
                    mode = "FAST MODE"
                else:
                    sleep_time = countdown
                    mode = "NORMAL MODE"
        else:
            sleep_time = countdown
            mode = "NORMAL MODE"

        logger.info("=" * 50)
        logger.info(f"[{mode}] Starting registration attempt...")
        workflow()
        logger.info(
            f"[{mode}] Registration attempt completed. Waiting {sleep_time} seconds before next attempt..."
        )
        time.sleep(sleep_time)
    except Exception as e:
        logger.error(f"Error during registration: {e}")
        # Use 1 second sleep on error during fast mode, countdown otherwise
        error_sleep = countdown
        if date_start:
            if len(date_start_str.split()) == 1:
                # Time-only format
                if current_date.strftime("%H:%M") == date_start.strftime("%H:%M"):
                    error_sleep = 1
            else:
                # Full datetime format
                if current_date.strftime("%d/%m/%Y %H:%M") == date_start.strftime(
                    "%d/%m/%Y %H:%M"
                ):
                    error_sleep = 1
        logger.info(f"Continuing... Next attempt in {error_sleep} seconds")
        time.sleep(error_sleep)
