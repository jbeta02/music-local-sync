from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from pathlib import Path
from time import sleep
from time import time
import os
import getpass
from dotenv import load_dotenv
import download_path

def extract():
    print("Extracting from Spotify")

    load_dotenv()

    # get password from user but dont show it while it is getting typed
    spotify_password = getpass.getpass("Enter Spotify password to automate login (will not be saved or displayed for your security): ")

    # Initialize the browser
    driver = webdriver.Firefox()

    # Navigate to a URL
    driver.get("https://exportify.net/")

    wait = WebDriverWait(driver, 20)

    # click Get Started
    get_started_button = wait.until(EC.visibility_of_element_located((By.ID, "loginButton")))
    get_started_button.click()

    # Login (expect user to already be logged in)
    # input id="username"
    username = wait.until(EC.visibility_of_element_located((By.ID, "username")))
    print(os.getenv("SPOTIFY_EMAIL"))
    username.send_keys(os.getenv("SPOTIFY_EMAIL"))

    # click continue
    continue_button = wait.until(EC.visibility_of_element_located((By.XPATH, "/html/body/div[1]/main/section/div/div/form/button/span")))
    continue_button.click()

    # log in with pasword
    login_password = wait.until(EC.visibility_of_element_located((By.XPATH, "/html/body/div[1]/main/section/div/div/div[2]/div/a")))
    login_password.click()

    # password
    # input id="password"
    username = wait.until(EC.visibility_of_element_located((By.ID, "password")))
    username.send_keys(spotify_password)

    # click login
    login_button = wait.until(EC.visibility_of_element_located((By.XPATH, "/html/body/div[1]/main/section/div/div/form/button/span")))
    login_button.click()

    # get linked songs row 
    row_base = "/html/body/div/div[2]/div/table/tbody/tr[x]/td[2]/a"
    table = wait.until(EC.visibility_of_all_elements_located((By.XPATH, "/html/body/div/div[2]/div/table/tbody/tr")))
    liked_songs_position = 1
    for position in range(1, len(table)):
        row_base =  driver.find_elements(By.XPATH, f"/html/body/div/div[2]/div/table/tbody/tr[{position}]/td[2]/a")
        if row_base[position-1].text == "Liked Songs":
            liked_songs_position = position
            break


    # click on export button 
    export_button = driver.find_element(By.ID, f"export{liked_songs_position-1}")
    export_button.click()

    # wait for download completion
    downloads_path = download_path.get_downloads_folder()
    file_name = "Liked_Songs.csv"
    target_file = downloads_path / file_name
    if download_path.is_file_ready(target_file):
        print(f"{file_name} downloaded")
    else:
        print("file not downloaded")

    # Close the entire browser session
    driver.quit()


if __name__ == "__main__":
    extract()