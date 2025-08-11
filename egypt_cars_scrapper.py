import time
import csv
import re
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from bs4 import BeautifulSoup
import pandas as pd
from datetime import datetime
import logging
import os

class Hatla2eeCarScraper:
    def __init__(self, start_page=1, end_page=800, delay=2):
        """
        Initialize the scraper
        :param start_page: Starting page number
        :param end_page: Ending page number 
        :param delay: Delay between requests in seconds
        """
        self.base_url = "https://eg.hatla2ee.com/en/car/page/{}"
        self.start_page = start_page
        self.end_page = end_page
        self.delay = delay
        self.driver = None
        self.scraped_data = []
        
        # Setup logging
        logging.basicConfig(level=logging.INFO, 
                          format='%(asctime)s - %(levelname)s - %(message)s')
        self.logger = logging.getLogger(__name__)
        
    def setup_driver(self):
        """Setup Chrome driver with appropriate options"""
        chrome_options = Options()
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-blink-features=AutomationControlled")
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option('useAutomationExtension', False)
        chrome_options.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
        chrome_options.add_argument("--disable-gpu")
        chrome_options.add_argument("--window-size=1920,1080")
        
        # Uncomment the next line if you want to run headless (faster but no visual)
        chrome_options.add_argument("--headless")
        
        try:
            # You may need to specify the path to your ChromeDriver
            # service = Service('/path/to/your/chromedriver')
            # self.driver = webdriver.Chrome(service=service, options=chrome_options)
            
            self.driver = webdriver.Chrome(options=chrome_options)
            self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            self.logger.info("Chrome driver initialized successfully")
        except Exception as e:
            self.logger.error(f"Failed to initialize Chrome driver: {e}")
            raise
    
    def parse_car_title(self, title_text):
        """
        Parse car title to extract company, model, and year
        :param title_text: Title text like "Nissan Sunny 2017"
        :return: Dictionary with parsed info
        """
        parts = title_text.strip().split()
        result = {
            'company': '',
            'model': '',
            'year': ''
        }
        
        if len(parts) >= 3:
            result['company'] = parts[0]
            result['model'] = parts[1]
            # Look for year (4 digits)
            for part in parts:
                if re.match(r'^\d{4}$', part):
                    result['year'] = part
                    break
        elif len(parts) == 2:
            result['company'] = parts[0]
            # Check if second part is year or model
            if re.match(r'^\d{4}$', parts[1]):
                result['year'] = parts[1]
            else:
                result['model'] = parts[1]
        elif len(parts) == 1:
            result['company'] = parts[0]
            
        return result
    
    def extract_car_features(self, car_element):
        """
        Extract car features from tooltips
        :param car_element: BeautifulSoup element
        :return: List of features
        """
        features = []
        tooltip_elements = car_element.find_all('i', class_='tooltipDef')
        
        for tooltip in tooltip_elements:
            title = tooltip.get('data-original-title', '').strip()
            if title:
                features.append(title)
        
        return features
    
    def clean_text(self, text):
        """Clean and normalize text"""
        if not text:
            return 'N/A'
        return ' '.join(text.strip().split())
    
    def extract_car_data(self, car_element):
        """
        Extract data from a single car listing element
        :param car_element: BeautifulSoup element containing car data
        :return: Dictionary with extracted car data
        """
        car_data = {
            'title': 'N/A',
            'company': 'N/A',
            'model': 'N/A',
            'year': 'N/A',
            'price': 'N/A',
            'mileage': 'N/A',
            'color': 'N/A',
            'transmission': 'N/A',
            'location': 'N/A',
            'date_posted': 'N/A',
            'features': 'N/A',
            'detail_link': 'N/A'
        }
        
        try:
            data_wrap = car_element.find('div', class_='newCarListUnit_data_wrap')
            if not data_wrap:
                return car_data
            
            data_contain = data_wrap.find('div', class_='newCarListUnit_data_contain')
            if not data_contain:
                return car_data
            
            # Extract title and parse it
            header = data_contain.find('div', class_='newCarListUnit_header')
            if header:
                title_link = header.find('a')
                if title_link:
                    car_data['title'] = self.clean_text(title_link.get_text())
                    href = title_link.get('href', 'N/A')
                    if href != 'N/A' and not href.startswith('http'):
                        car_data['detail_link'] = 'https://eg.hatla2ee.com' + href
                    else:
                        car_data['detail_link'] = href
                    
                    # Parse title for company, model, year
                    parsed_title = self.parse_car_title(car_data['title'])
                    car_data.update(parsed_title)
            
            # Extract meta tags (contains mileage, location, color, transmission)
            meta_tags = data_contain.find('div', class_='newCarListUnit_metaTags')
            if meta_tags:
                # Extract color from specific span with class 'newCarListUnit_metaTag mob_hidden'
                color_span = meta_tags.find('span', class_='newCarListUnit_metaTag mob_hidden')
                if color_span:
                    color_text = self.clean_text(color_span.get_text())
                    # Make sure it's not mileage or other data
                    if color_text and 'km' not in color_text.lower() and not any(char.isdigit() for char in color_text):
                        car_data['color'] = color_text
                
                # Get all spans and links for other data
                meta_elements = meta_tags.find_all(['span', 'a'])
                
                for element in meta_elements:
                    text = self.clean_text(element.get_text())
                    
                    # Check for mileage (contains 'Km' or 'km')
                    if 'km' in text.lower() and any(char.isdigit() for char in text):
                        car_data['mileage'] = text
                    
                    # Check for transmission (Automatic/Manual)
                    elif text.lower() in ['automatic', 'manual']:
                        car_data['transmission'] = text
                    
                    # Check for location (links to city pages)
                    elif element.name == 'a' and '/city/' in element.get('href', ''):
                        car_data['location'] = text
                
                # Fallback: If location still not found, look for newCarListUnit_metaLink spans
                if car_data['location'] == 'N/A':
                    meta_link_spans = meta_tags.find_all('span', class_='newCarListUnit_metaLink')
                    for span in meta_link_spans:
                        text = self.clean_text(span.get_text())
                        # Check if it's likely a location (not a car brand/model)
                        if (text and 
                            text.lower() not in ['nissan', 'toyota', 'hyundai', 'kia', 'bmw', 'mercedes', 'audi', 'volkswagen', 'ford', 'chevrolet', 'honda', 'mazda', 'mitsubishi', 'peugeot', 'renault', 'fiat', 'skoda', 'opel', 'suzuki', 'dacia'] and
                            'km' not in text.lower() and
                            text.lower() not in ['automatic', 'manual'] and
                            not text.replace(',', '').replace(' ', '').isdigit()):  # Not pure numbers like "50,000"
                            car_data['location'] = text
                            break
            
            # Extract date posted
            date_element = data_contain.find('div', class_='otherData_Date')
            if date_element:
                date_span = date_element.find('span')
                if date_span:
                    car_data['date_posted'] = self.clean_text(date_span.get_text())
            
            # Extract features from tooltips
            features = self.extract_car_features(data_contain)
            if features:
                car_data['features'] = ' | '.join(features)
            
            # Extract price from footer
            footer = car_element.find('div', class_='newCarListUnit_footer')
            if footer:
                price_div = footer.find('div', class_='main_price')
                if price_div:
                    price_link = price_div.find('a')
                    if price_link:
                        car_data['price'] = self.clean_text(price_link.get_text())
            
        except Exception as e:
            self.logger.error(f"Error extracting car data: {e}")
            car_data['extraction_error'] = str(e)
            
        return car_data
    
    def scrape_page(self, page_num):
        """
        Scrape a single page
        :param page_num: Page number to scrape
        :return: List of car data dictionaries
        """
        url = self.base_url.format(page_num)
        self.logger.info(f"Scraping page {page_num}: {url}")
        
        try:
            self.driver.get(url)
            
            # Wait for the car listings to load
            wait = WebDriverWait(self.driver, 15)
            wait.until(EC.presence_of_element_located((By.CLASS_NAME, "CarListWrapper")))
            
            # Additional wait for dynamic content
            time.sleep(self.delay)
            
            # Get page source and parse with BeautifulSoup
            soup = BeautifulSoup(self.driver.page_source, 'html.parser')
            
            # Find the main container
            car_list_wrapper = soup.find('div', class_='CarListWrapper')
            if not car_list_wrapper:
                self.logger.warning(f"CarListWrapper not found on page {page_num}")
                return []
            
            # Find all car units (both types)
            car_units = car_list_wrapper.find_all('div', class_=['newCarListUnit_contain newPDealUnit', 'newCarListUnit_contain'])
            self.logger.info(f"Found {len(car_units)} car listings on page {page_num}")
            
            if len(car_units) == 0:
                self.logger.warning(f"No car units found on page {page_num} - might be end of results")
                return []
            
            page_data = []
            for i, car_unit in enumerate(car_units):
                car_data = self.extract_car_data(car_unit)
                car_data['page_number'] = page_num
                car_data['listing_position'] = i + 1
                page_data.append(car_data)
            
            return page_data
            
        except Exception as e:
            self.logger.error(f"Error scraping page {page_num}: {e}")
            return []
    
    def scrape_all_pages(self):
        """Scrape all pages from start_page until no more data is found"""
        self.setup_driver()
        
        try:
            empty_pages_count = 0
            max_empty_pages = 5  # Stop if 5 consecutive pages are empty
            page_num = self.start_page
            
            while True:
                # If end_page is specified, respect it
                if self.end_page is not None and page_num > self.end_page:
                    self.logger.info(f"Reached specified end page {self.end_page}, stopping")
                    break
                
                page_data = self.scrape_page(page_num)
                
                if not page_data:
                    empty_pages_count += 1
                    self.logger.warning(f"No data found on page {page_num} (empty page {empty_pages_count}/{max_empty_pages})")
                    
                    if empty_pages_count >= max_empty_pages:
                        self.logger.info(f"Found {max_empty_pages} consecutive empty pages, reached end of available data")
                        break
                else:
                    empty_pages_count = 0  # Reset counter
                    self.scraped_data.extend(page_data)
                    self.logger.info(f"Successfully scraped {len(page_data)} cars from page {page_num} (Total: {len(self.scraped_data)})")
                
                # Add delay between pages
                # time.sleep(self.delay)
                
                # Save progress every 100 pages
                # if page_num % 100 == 0:
                #     self.save_progress(f"progress_page_{page_num}")
                
                # page_num += 1
                    
        except KeyboardInterrupt:
            self.logger.info("Scraping interrupted by user")
        except Exception as e:
            self.logger.error(f"Error during scraping: {e}")
        finally:
            if self.driver:
                self.driver.quit()
                self.logger.info("Chrome driver closed")
    
    def save_progress(self, filename_suffix=""):
        """Save current progress to CSV"""
        if not self.scraped_data:
            return
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f'hatla2ee_cars_{filename_suffix}_{timestamp}.csv' if filename_suffix else f'hatla2ee_cars_{timestamp}.csv'
        
        try:
            df = pd.DataFrame(self.scraped_data)
            df.to_csv(filename, index=False, encoding='utf-8-sig')
            self.logger.info(f"Progress saved to {filename} ({len(self.scraped_data)} records)")
        except Exception as e:
            self.logger.error(f"Error saving progress: {e}")
    
    def save_to_csv(self, filename=None):
        """
        Save scraped data to CSV file
        :param filename: Output filename (optional)
        """
        if not self.scraped_data:
            self.logger.warning("No data to save")
            return
        
        if not filename:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f'hatla2ee_cars_final_{timestamp}.csv'
        
        try:
            # Convert to DataFrame for better handling
            df = pd.DataFrame(self.scraped_data)
            
            # Reorder columns for better readability (removed page_number, listing_position, scraped_at)
            column_order = [
                'title', 'company', 'model', 'year', 'price', 'mileage', 
                'color', 'transmission', 'location', 'date_posted', 'features',
                'detail_link'
            ]
            
            # Only include columns that exist
            existing_columns = [col for col in column_order if col in df.columns]
            df = df[existing_columns]
            
            df.to_csv(filename, index=False, encoding='utf-8-sig')
            self.logger.info(f"Final data saved to {filename} ({len(self.scraped_data)} records)")
            
        except Exception as e:
            self.logger.error(f"Error saving data: {e}")
    
    def get_summary(self):
        """Get summary of scraped data"""
        if not self.scraped_data:
            return "No data scraped"
        
        total_cars = len(self.scraped_data)
        pages_scraped = len(set(car.get('page_number', 0) for car in self.scraped_data))
        
        # Get some statistics
        companies = [car.get('company', 'N/A') for car in self.scraped_data]
        company_counts = pd.Series(companies).value_counts().head(5)
        
        return f"""
Scraping Summary:
- Total cars scraped: {total_cars}
- Pages scraped: {pages_scraped}
- Average cars per page: {total_cars/pages_scraped:.1f}
- Top 5 car companies: {dict(company_counts)}
- Scraped at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
"""

def main():
    """Main function to run the scraper"""
    # Configuration
    START_PAGE = 1
    END_PAGE = 800  # As requested
    DELAY = 2  # Delay between requests in seconds
    
    print("=" * 60)
    print("HATLA2EE CAR SCRAPER")
    print("=" * 60)
    print(f"Configuration:")
    print(f"- Pages to scrape: {START_PAGE} to {END_PAGE}")
    print(f"- Delay between requests: {DELAY} seconds")
    print(f"- Estimated time: {(END_PAGE - START_PAGE + 1) * DELAY / 60:.1f} minutes")
    print("=" * 60)
    
    # Create scraper instance
    scraper = Hatla2eeCarScraper(start_page=START_PAGE, end_page=END_PAGE, delay=DELAY)
    
    try:
        # Scrape data
        print("Starting scraping process...")
        scraper.scrape_all_pages()
        
        # Print summary
        print(scraper.get_summary())
        
        # Save final data
        scraper.save_to_csv()
        
        print("Scraping completed successfully!")
        
    except KeyboardInterrupt:
        print("\nScraping interrupted by user")
        print("Saving current progress...")
        scraper.save_to_csv("interrupted")
        print("Progress saved!")
    except Exception as e:
        print(f"Error occurred: {e}")
        if scraper.scraped_data:
            print("Saving current progress...")
            scraper.save_to_csv("error")

if __name__ == "__main__":
    main()