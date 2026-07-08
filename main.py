import time
import os
import requests
import re
from datetime import datetime, timezone, timedelta
from dotenv import load_dotenv
from bs4 import BeautifulSoup
from flask import Flask
import logging
from requests.exceptions import RequestException

app = Flask(__name__)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger(__name__)
IST = timezone(timedelta(hours=5, minutes=30))

load_dotenv()
BS_CONFIG = {
    'ENQUIRY_BLOCK_SELECTOR': "div.media.align-items-center.rounded.border.mb-3",
    'DETAILS_LINE_SELECTOR': "div.media-body p.text-body small",
    'CAR_LINE_SELECTOR': "div.media-body h6 a",
    'PART_NAME_SELECTOR': "div.media-body strong",
    'PART_CONDITION_SELECTOR': "div.media-body p.mb-0 small strong",
    'PHONE_BTN_SELECTOR': "a[onClick*='tel:']",
    'WHATSAPP_BTN_SELECTOR': ".d-flex.justify-content-center a:nth-child(2)",
    'EMAIL_LINK_SELECTOR': "a[href^='mailto:']",
}
class Config:
    def __init__(self, login_url, enquiries_url, username, password):
        self.LOGIN_URL = login_url
        self.ENQUIRIES_URL = enquiries_url
        self.USERNAME = username
        self.PASSWORD = password


def clean_phone_number(number: str) -> str:

    if not number:
        return "N/A"

    digits = re.sub(r"\D", "", str(number))

    if len(digits) >= 10:
        return digits[-10:]

    return "N/A"


def format_datetime(date_string: str) -> str:
    if not date_string or date_string == "N/A":
        return "N/A"

    try:
        dt = datetime.strptime(date_string.strip(), "%d-%b-%Y %I:%M %p")
        dt = dt.replace(tzinfo=IST)
        return dt.isoformat()
    except Exception:
        logger.exception("Failed to parse datetime: %s", date_string)
        return date_string

def get_first_page_info(config: Config):
    session = requests.Session()

    headers = {
        "User-Agent": "Mozilla/5.0"
    }

    try:
        logger.info("Opening login page: %s", config.LOGIN_URL)

        response = session.get(
            config.LOGIN_URL,
            headers=headers,
            timeout=30
        )
        response.raise_for_status()

        logger.info(
            "Login page loaded successfully. Status=%s",
            response.status_code
        )

        payload = {
            "username": config.USERNAME,
            "password": config.PASSWORD,
            "submit": "Login"
        }

        logger.info(
            "Attempting login for user '%s'",
            config.USERNAME
        )

        login_response = session.post(
            config.LOGIN_URL,
            data=payload,
            headers=headers,
            allow_redirects=True,
            timeout=30
        )

        login_response.raise_for_status()

        logger.info(
            "Login request completed. Status=%s Final URL=%s",
            login_response.status_code,
            login_response.url
        )

        if "login" in login_response.url.lower():
            logger.warning(
                "Still on login page after POST. Login may have failed."
            )

        logger.info("Fetching enquiries page...")

        enquiries_response = session.get(
            config.ENQUIRIES_URL,
            headers=headers,
            timeout=30
        )

        enquiries_response.raise_for_status()

        logger.info(
            "Enquiries page fetched successfully. Status=%s Length=%d bytes",
            enquiries_response.status_code,
            len(enquiries_response.text)
        )

        if "login" in enquiries_response.url.lower():
            logger.error(
                "Session appears unauthenticated. Redirected back to login."
            )

        return enquiries_response.text

    except RequestException as e:
        logger.exception("HTTP request failed: %s", e)
        return None

    except Exception as e:
        logger.exception("Unexpected error while fetching enquiries: %s", e)
        return None


def extract_data_from_html(html_source: str, bs_config: dict) -> list[dict]:
    """
    Extract enquiry information from the HTML source.

    Args:
        html_source: HTML returned from the enquiries page.
        bs_config: Dictionary containing CSS selectors.

    Returns:
        List of enquiry dictionaries.
    """

    if not html_source:
        logger.error("No HTML source received for parsing.")
        return []

    logger.info("Starting HTML parsing...")

    try:
        soup = BeautifulSoup(html_source, "html.parser")
    except Exception:
        logger.exception("Failed to parse HTML using BeautifulSoup.")
        return []

    enquiries_blocks = soup.select(bs_config["ENQUIRY_BLOCK_SELECTOR"])

    logger.info("Found %d enquiry block(s).", len(enquiries_blocks))

    scraped_data = []

    for index, block in enumerate(enquiries_blocks, start=1):
        logger.debug("Parsing enquiry %d", index)

        data_entry = {
            "DateTime": "N/A",
            "Ref_No": "N/A",
            "Location": "N/A",
            "Customer_Name": "N/A",
            "Car_Details": "N/A",
            "Part_Name": "N/A",
            "Part_Condition": "N/A",
            "Phone_Number": "N/A",
            "WhatsApp_Number": "N/A",
        }

        try:
            # -------------------------
            # Details
            # -------------------------
            details = block.select_one(bs_config["DETAILS_LINE_SELECTOR"])

            if details:
                parts = [x.strip() for x in details.get_text(strip=True).split(" | ")]

                if len(parts) > 0:
                    data_entry["DateTime"] = format_datetime(parts[0])

                if len(parts) > 1:
                    data_entry["Ref_No"] = parts[1].replace("Ref No:", "").strip()

                if len(parts) > 2:
                    data_entry["Location"] = parts[2]

                if len(parts) > 3:
                    data_entry["Customer_Name"] = parts[3]

            # -------------------------
            # Car Details
            # -------------------------
            car = block.select_one(bs_config["CAR_LINE_SELECTOR"])
            if car:
                data_entry["Car_Details"] = car.get_text(strip=True)

            # -------------------------
            # Part Name
            # -------------------------
            part = block.select_one(bs_config["PART_NAME_SELECTOR"])
            if part:
                data_entry["Part_Name"] = part.get_text(strip=True)

            # -------------------------
            # Part Condition
            # -------------------------
            condition = block.select_one(bs_config["PART_CONDITION_SELECTOR"])
            if condition:
                data_entry["Part_Condition"] = (
                    condition.get_text(strip=True)
                    .replace("Part Condition:", "")
                    .strip()
                )

            # -------------------------
            # Phone
            # -------------------------
            phone = block.select_one(bs_config["PHONE_BTN_SELECTOR"])

            if phone and phone.has_attr("onclick"):
                onclick = phone["onclick"]

                raw_phone = (
                    onclick.split(",")[-3]
                        .split(":")[-1]
                        .rstrip("'")
                )

                data_entry["Phone_Number"] = clean_phone_number(raw_phone)

            # -------------------------
            # WhatsApp
            # -------------------------
            whatsapp = block.select_one(bs_config["WHATSAPP_BTN_SELECTOR"])

            if whatsapp and whatsapp.has_attr("onclick"):
                onclick = whatsapp["onclick"]

                raw_whatsapp = (
                    onclick.split(",")[-3]
                        .split("&&")[0]
                        .split("=")[-1]
                )

                data_entry["WhatsApp_Number"] = clean_phone_number(raw_whatsapp)

        except Exception:
            logger.exception(
                "Failed while parsing enquiry #%d (Ref No: %s)",
                index,
                data_entry["Ref_No"]
            )

        scraped_data.append(data_entry)

    logger.info(
        "Parsing completed successfully. Extracted %d enquiry records.",
        len(scraped_data)
    )

    return scraped_data


def print_hi(name):
    print(f'Hi, {name}')


@app.route("/latest", methods=["GET"])
def latest():

    logger.info("========== New /latest request ==========")

    currentConfig = Config(
        login_url=os.getenv("LOGIN_URL"),
        enquiries_url=os.getenv("ENQUIRIES_URL"),
        username="09218097986",
        password=os.getenv("PASSWORD")
    )

    html_source = get_first_page_info(currentConfig)

    if not html_source:
        logger.error("Failed to retrieve HTML.")
        return {"success": False, "message": "Unable to fetch enquiries page."}, 500

    logger.info("Starting HTML parsing")

    scraped_data = extract_data_from_html(html_source, BS_CONFIG)

    logger.info(
        "Parsing completed. %d enquiries found.",
        len(scraped_data)
    )

    return {
        "success": True,
        "count": len(scraped_data),
        "data": scraped_data
    }


if __name__ == '__main__':
    print_hi('PyCharm')
    app.run(debug=True)
