import json
import os
import time
import requests
import re
import glob
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def sanitize_filename(name):
    return re.sub(r'[\\/*?:"<>|]', "", name).strip()


def download_file(url, save_path):
    try:
        response = requests.get(url, stream=True, verify=False, timeout=20)
        if response.status_code == 200:
            with open(save_path, "wb") as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)
            print(f"  [다운로드 성공] {os.path.basename(save_path)}")
            return True
    except Exception:
        pass
    return False


# 🌟 최적화 포인트: 드라이버 초기화 과정을 함수로 묶어서 재사용 가능하게 만듭니다.
def init_driver():
    chrome_options = Options()
    chrome_options.add_argument("--ignore-certificate-errors")
    chrome_options.add_argument("--allow-insecure-localhost")
    chrome_options.add_argument("--headless")
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument("--window-size=1920,1080")

    driver = webdriver.Chrome(
        service=Service(ChromeDriverManager().install()), options=chrome_options
    )

    # 페이지 자체가 무한 로딩되는 것을 방지 (30초 제한)
    driver.set_page_load_timeout(30)
    wait = WebDriverWait(driver, 8)
    return driver, wait


def main():
    json_path = "km_top1000_words.json"
    if not os.path.exists(json_path):
        print(f"[에러] {json_path} 파일이 존재하지 않습니다.")
        return

    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    save_dir = "KSD_Media"
    os.makedirs(save_dir, exist_ok=True)
    base_url = "https://ksd.moeys.gov.kh"

    print("🚀 수어 멀티미디어 데이터 수집 프로그램을 시작합니다.")

    # 초기 드라이버 세팅
    driver, wait = init_driver()
    driver.get(base_url)
    time.sleep(2)

    executor = ThreadPoolExecutor(max_workers=5)

    for item in data["words"]:
        khmer_word = item["targetWord"]
        english_word = item["englishWord"]
        file_base_name = sanitize_filename(f"{khmer_word} - {english_word}")

        existing_files = glob.glob(os.path.join(save_dir, f"{file_base_name}*"))
        if existing_files:
            print(f"⏭️ [스킵] 이미 수집된 단어입니다: {khmer_word} ({english_word})")
            continue

        print(f"\n🔎 검색 진행 중: {khmer_word} ({english_word})")

        try:
            try:
                search_btn = wait.until(
                    EC.element_to_be_clickable(
                        (By.XPATH, "//i[text()='search']/ancestor::button")
                    )
                )
                search_btn.click()
            except:
                pass

            search_input = wait.until(
                EC.visibility_of_element_located(
                    (By.CSS_SELECTOR, "input[type='text']")
                )
            )

            search_input.send_keys(Keys.CONTROL + "a")
            search_input.send_keys(Keys.BACKSPACE)
            search_input.send_keys(khmer_word)
            search_input.send_keys(Keys.RETURN)

            list_item = wait.until(
                EC.element_to_be_clickable(
                    (By.XPATH, f"//*[contains(text(), '{khmer_word}')]")
                )
            )
            list_item.click()

            detail_pane = wait.until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "div.flex.lg8"))
            )
            time.sleep(1)

            try:
                video_element = detail_pane.find_element(
                    By.CSS_SELECTOR, "video.vjs-tech"
                )
                video_src = video_element.get_attribute("src")
                if video_src:
                    full_video_url = urljoin(base_url, video_src)
                    video_save_path = os.path.join(save_dir, f"{file_base_name}.mp4")
                    executor.submit(download_file, full_video_url, video_save_path)
            except:
                pass

            try:
                img_elements = detail_pane.find_elements(
                    By.CSS_SELECTOR, "img[src*='/storage/attachments/']"
                )
                img_idx = 1
                for img_el in img_elements:
                    img_src = img_el.get_attribute("src")
                    if img_src:
                        if ".svg" in img_src or (
                            img_el.get_attribute("height")
                            and int(img_el.get_attribute("height")) < 20
                        ):
                            continue
                        full_img_url = urljoin(base_url, img_src)
                        ext = "png" if ".png" in img_src.lower() else "jpg"
                        img_save_path = os.path.join(
                            save_dir, f"{file_base_name}_{img_idx}.{ext}"
                        )
                        executor.submit(download_file, full_img_url, img_save_path)
                        img_idx += 1
            except:
                pass

        except Exception as e:
            # 🌟 최적화 포인트: 단순 새로고침이 아닌, 브라우저 강제 종료 및 재부팅
            print(f"  [치명적 오류 발생] {khmer_word} 탐색 중 크롬 드라이버 응답 없음.")
            print("  [자가 복구] 브라우저를 강제 종료하고 새 창을 띄웁니다...")

            try:
                driver.quit()  # 기존의 죽어버린 드라이버를 강제로 죽여 좀비 프로세스 방지
            except:
                pass

            # 드라이버 재초기화
            driver, wait = init_driver()
            try:
                driver.get(base_url)
                time.sleep(2)
            except:
                print(
                    "  [네트워크 에러] 기본 URL 접속에도 실패했습니다. 인터넷 연결을 확인하세요."
                )

            continue  # 다음 단어로 계속 진행

    print("\n⏳ 모든 탐색 완료. 백그라운드 다운로드가 끝날 때까지 잠시 대기합니다...")
    executor.shutdown(wait=True)

    try:
        driver.quit()
    except:
        pass
    print("🎉 1,000개 단어에 대한 수어 멀티미디어 수집이 모두 끝났습니다!")


if __name__ == "__main__":
    main()
