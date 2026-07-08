import time
import os
import requests
from dotenv import load_dotenv
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from bs4 import BeautifulSoup
from flask import Flask

app = Flask(__name__)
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


# def get_first_page_info(config: Config):
#     chrome_options = Options()
#     # chrome_options.add_argument("--headless=new")
#     chrome_options.add_argument("--no-sandbox")
#     chrome_options.add_argument("--disable-dev-shm-usage")
#     chrome_options.add_argument("--disable-gpu")
#     chrome_options.add_argument("--disable-dev-tools")
#     chrome_options.add_argument("--remote-debugging-port=9222")
#     chrome_options.add_argument("--window-size=1920,1080")
#     service = Service()
#     driver = None
#
#     try:
#         driver = webdriver.Chrome(service=service, options=chrome_options)
#         print("Driver Initialized")
#         driver.get(config.LOGIN_URL)
#         print("Login Page opened")
#         WebDriverWait(driver, 5)
#         usernameField = driver.find_element(By.NAME, "username")
#         passwordField = driver.find_element(By.NAME, "password")
#         loginButton = driver.find_element(By.NAME, 'submit')
#         print("Input fields fetched")
#         time.sleep(2)
#         usernameField.send_keys(config.USERNAME)
#         passwordField.send_keys(config.PASSWORD)
#         print("Sent login creds")
#         loginButton.click()
#         print("Button clicked")
#         WebDriverWait(driver, 5)
#         driver.get(config.ENQUIRIES_URL)
#         print("Loaded enquiries page")
#
#         return driver.page_source
#
#     except Exception as e:
#         print(f"An error occurred during the selenium execution: {e}")
#     finally:
#         if driver:
#             time.sleep(5)
#             driver.quit()
#             print("browser session ended")


def get_first_page_info(config: Config):
    session = requests.Session()

    headers = {
        "User-Agent": "Mozilla/5.0"
    }

    try:
        # Get login page (establish session cookies)
        session.get(config.LOGIN_URL, headers=headers)

        # Login
        payload = {
            "username": config.USERNAME,
            "password": config.PASSWORD,
            "submit": "Login"
        }
        print(payload)
        # print(session)
        login_response = session.post(
            config.LOGIN_URL,
            data=payload,
            headers=headers,
            allow_redirects=True
        )
        print(login_response)

        # print(f"Login Status: {login_response.text}")

        # Fetch enquiries page
        enquiries_response = session.get(
            config.ENQUIRIES_URL,
            headers=headers
        )

        print(f"Enquiries Status: {enquiries_response.status_code}")

        return enquiries_response.text

    except Exception as e:
        print(f"Error: {e}")
        return None



def extract_data_from_html(html_source:str, bs_config: dict) -> list[dict]:
    if not html_source:
        print("No HTML provided")
        return []
    print("Loaded HTML source")
    soup = BeautifulSoup(html_source, 'html.parser')
    scrapped_data = []
    enquiries_blocks = soup.select(bs_config['ENQUIRY_BLOCK_SELECTOR'])
    print(f"{len(enquiries_blocks)} enquiry blocks for parsing")
    for block in enquiries_blocks:
        data_entry = {}

        try:
            detailed_line_element = block.select_one(bs_config['DETAILS_LINE_SELECTOR'])
            if detailed_line_element:
                details_text = detailed_line_element.text.strip()
                parts = [p.strip() for p in details_text.split(' | ')]
                data_entry['DateTime'] = parts[0] if len(parts) > 0 else "N/A"
                data_entry['Ref_No'] = parts[1].replace("Ref No:", "").strip() if len(parts) > 1 else "N/A"
                data_entry['Location'] = parts[2] if len(parts) > 2 else "N/A"
                data_entry['Customer_Name'] = parts[3] if len(parts) > 3 else "N/A"
            else:
                data_entry['DateTime'] = data_entry['Ref_No'] = data_entry['Location'] = data_entry[
                    'Customer_Name'] = "N/A"

        except Exception as e:
            print(f"An error occurred during the selenium execution: {e}")

        try:
            car_line_element = block.select_one(bs_config['CAR_LINE_SELECTOR'])
            data_entry['Car_Details'] = car_line_element.text.strip() if car_line_element else "N/A"
        except Exception:
            data_entry['Car_Details'] = "N/A"

        try:
            part_name_element = block.select_one(bs_config['PART_NAME_SELECTOR'])
            data_entry['Part_Name'] = part_name_element.text.strip() if part_name_element else "N/A"
        except Exception:
            data_entry['Part_Name'] = "N/A"

        try:
            part_condition_element = block.select_one(bs_config['PART_CONDITION_SELECTOR'])
            # Assuming the text is "Part Condition: Used"
            data_entry['Part_Condition'] = part_condition_element.text.replace("Part Condition:",
                                                                               "").strip() if part_condition_element else "N/A"
        except Exception:
            data_entry['Part_Condition'] = "N/A"
        data_entry['Phone_Number'] = "0"

        try:
            phone_btn = block.select_one(bs_config['PHONE_BTN_SELECTOR'])
            if phone_btn and phone_btn.has_attr('onclick'):
                onclick_value = phone_btn['onclick']
                number = onclick_value.split(",")[-3].split(":")[-1].rstrip("'")
                data_entry['Phone_Number'] = number
        except Exception as e:
            print(f"An error occurred during the selenium execution: {e}")
            pass

        try:
            whatsapp_element = block.select_one(bs_config['WHATSAPP_BTN_SELECTOR'])
            # print(whatsapp_element)
            if whatsapp_element and whatsapp_element.has_attr('onclick'):
                # print(whatsapp_element['onclick'])
                wa_number = whatsapp_element['onclick'].split(",")[-3].split("&&")[0].split("=")[-1]
                # print(wa_number)
                data_entry['WhatsApp_Number'] = wa_number
            else:
                data_entry['WhatsApp_Number'] = "N/A"

        except Exception as e:
            print(f"An error occurred during the selenium execution: {e}")
            data_entry['WhatsApp_Number'] = "N/A"
        scrapped_data.append(data_entry)
    return scrapped_data

def print_hi(name):
    print(f'Hi, {name}')


@app.route('/latest', methods=['GET'])
def latest():
    currentConfig = Config(
        login_url=os.getenv("LOGIN_URL"),
        enquiries_url=os.getenv("ENQUIRIES_URL"),
        username="09218097986",
        password=os.getenv("PASSWORD")
    )
    print("Starting...")
    htmlSource = get_first_page_info(currentConfig)
    print("HTML source fetched")
    print("Starting HTML Parser")
    scrapped_data = extract_data_from_html(htmlSource, BS_CONFIG)
    return scrapped_data


if __name__ == '__main__':
    print_hi('PyCharm')
    app.run(debug=True)
