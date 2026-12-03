from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from pathlib import Path
from time import sleep

def download(song_url):

    # Initialize the browser
    driver = webdriver.Firefox()

    # Navigate to a URL
    driver.get("https://yt-to-mp3.net/")

    wait = WebDriverWait(driver, 10)

    # input link
    input_box = wait.until(EC.visibility_of_element_located((By.ID, "link")))
    input_box.send_keys(song_url)

    # click convet
    # <button type="submit">Convert</button>
    convert = driver.find_element(By.XPATH, "/html/body/form/div[3]/div[2]/button")
    convert.click()

    # wait for conversion to complete
    complete = wait.until(EC.visibility_of_element_located((By.XPATH, "/html/body/form/div[2]")))
    wait_time = 30
    while not complete.text == "completed" and wait_time != 0:
        sleep(1)
        wait_time -= 1
        complete = wait.until(EC.visibility_of_element_located((By.XPATH, "/html/body/form/div[2]")))

    if wait_time == 0:
        print("conversion not completed")

    # get title for download verification
    # /html/body/form/div[1]/label  text 
    song_name = wait.until(EC.visibility_of_element_located((By.XPATH, "/html/body/form/div[1]/label"))).text

    # click download
    # <button class="download" type="button">Download</button>
    download = wait.until(EC.visibility_of_element_located((By.XPATH, "/html/body/form/div[3]/button[2]")))
    download.click()

    # wait for download to appear
    downloads_path = Path.home() / "Downloads"
    target_file = downloads_path / f"{song_name}.mp3"
    wait_time = 10
    while not target_file.is_file() and wait_time != 0:
        sleep(1)
        wait_time -= 1
    if wait_time == 0:
        print("song not downloaded")
    else:
        print(f"{song_name} downloaded")


    # Close the entire browser session
    driver.quit()

if __name__ == "__main__":
    download()