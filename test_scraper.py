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
        else:
            print(f"  [다운로드 실패] {os.path.basename(save_path)} - Status: {response.status_code}")
    except Exception as e:
        print(f"  [다운로드 에러] {os.path.basename(save_path)} - {str(e)}")
    return False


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

    driver.set_page_load_timeout(30)
    wait = WebDriverWait(driver, 15) # Increased wait time
    return driver, wait


def main():
    json_path = "km_top1000_words.json"
    if not os.path.exists(json_path):
        print(f"[에러] {json_path} 파일이 존재하지 않습니다.")
        return

    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    save_dir = "KSD_Media_Test"
    os.makedirs(save_dir, exist_ok=True)
    base_url = "https://ksd.moeys.gov.kh"

    print("🚀 수어 멀티미디어 데이터 수집 테스트 프로그램을 시작합니다.")

    driver, wait = init_driver()
    try:
        driver.get(base_url)
    except Exception as e:
        print(f"초기 로딩 실패: {e}")
        return
    
    time.sleep(2)

    executor = ThreadPoolExecutor(max_workers=5)

    # Test only first 5 words
    for item in data["words"][:5]:
        khmer_word = item["targetWord"]
        english_word = item["englishWord"]
        file_base_name = sanitize_filename(f"{khmer_word} - {english_word}")

        print(f"\n🔎 검색 진행 중: {khmer_word} ({english_word})")

        try:
            try:
                # Try to click search button if it's not open
                search_btn = wait.until(
                    EC.element_to_be_clickable(
                        (By.XPATH, "//i[text()='search']/ancestor::button")
                    )
                )
                search_btn.click()
                time.sleep(0.5)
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
            
            # Wait for results to load
            time.sleep(2)

            try:
                # Look for exact match first if possible, or any match
                list_item = wait.until(
                    EC.element_to_be_clickable(
                        (By.XPATH, f"//div[contains(@class, 'v-list-item__title') and contains(text(), '{khmer_word}')]")
                    )
                )
                list_item.click()
            except Exception as e:
                print(f"  [결과 없음/클릭 실패] {khmer_word}: {e}")
                continue

            # Wait for detail pane
            detail_pane = wait.until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "div.flex.lg8"))
            )
            time.sleep(1)

            # Video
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
                print(f"  [비디오 없음] {khmer_word}")

            # Images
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
                if img_idx == 1:
                     print(f"  [이미지 없음] {khmer_word}")
            except:
                pass

        except Exception as e:
            print(f"  [에러 발생] {khmer_word}: {str(e)}")
            driver.quit()
            driver, wait = init_driver()
            driver.get(base_url)
            time.sleep(2)
            continue

    print("\n⏳ 모든 탐색 완료. 백그라운드 다운로드가 끝날 때까지 잠시 대기합니다...")
    executor.shutdown(wait=True)

    try:
        driver.quit()
    except:
        pass
    print("🎉 테스트 종료!")


if __name__ == "__main__":
    main()
