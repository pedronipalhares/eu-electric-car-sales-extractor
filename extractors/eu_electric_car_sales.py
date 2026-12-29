import pandas as pd
import requests
import ssl
import urllib3
import warnings
import logging
import io
from urllib3.util.ssl_ import create_urllib3_context
from pathlib import Path
import os
import sys

# Add the parent directory to the Python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from import_utils import ensure_datasets_dir, save_dataset

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Offline compatibility.
from offline_io import track_run, record_series  # noqa: E402
OFFLINE_ENABLED = True

# Disable SSL warnings
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
warnings.simplefilter(action='ignore', category=FutureWarning)
warnings.filterwarnings("ignore")

class TLSAdapter(requests.adapters.HTTPAdapter):
    def init_poolmanager(self, *args, **kwargs):
        ctx = create_urllib3_context()
        ctx.check_hostname=True
        ctx.verify_mode = ssl.CERT_REQUIRED
        kwargs['ssl_context'] = ctx
        return super(TLSAdapter, self).init_poolmanager(*args, **kwargs)

class EUElectricCarSalesExtractor:
    def __init__(self):
        self.filename = 'EU_ELECTRIC_CAR_SALES_SHARE.csv'
        self.base_url = 'https://alternative-fuels-observatory.ec.europa.eu/sites/default/files/csv/european-union-eu27/market_share_new_registrations_m1.csv'
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Connection': 'keep-alive',
        }
        
    def _fetch_data(self):
        """Fetch data from the Alternative Fuels Observatory website"""
        try:
            logger.info("Fetching EU Electric Car Sales Share data...")
            
            # Create session with TLS adapter
            session = requests.Session()
            session.mount('https://', TLSAdapter())
            
            # Get the CSV file
            response = requests.get(
                self.base_url, 
                headers=self.headers,
                verify=True
            )
            
            logger.info(f"Response status code: {response.status_code}")
            
            if response.status_code != 200:
                logger.error(f"Error fetching data: {response.status_code}")
                return None
            
            # Process the CSV file
            df = pd.read_csv(io.StringIO(response.content.decode('utf-8')))
            
            return df
            
        except Exception as e:
            logger.error(f"Error fetching data: {str(e)}")
            return None
    
    def _process_data(self, df):
        """Process the raw data into a standardized format"""
        try:
            if df is None or df.empty:
                logger.error("No data to process")
                return None
                
            logger.info("Processing EU Electric Car Sales Share data...")
            logger.info(f"Initial DataFrame shape: {df.shape}")
            logger.info(f"Initial columns: {df.columns.tolist()}")
            logger.info(f"First few rows:\n{df.head()}")
            
            # Filter and rename columns
            df = df.filter(['YEAR', 'BEV', 'PHEV'])
            df.columns = ['Year', 'BEV', 'PHEV']
            
            # Calculate Electric and Hybrid share
            df['Electric_and_Hybrid'] = df['BEV'] + df['PHEV']
            
            # Create Date column
            df['Date'] = pd.to_datetime(dict(year=df.Year, month=1, day=1))
            
            # Drop Year column
            df = df.drop('Year', axis=1)
            
            # Sort by date
            df = df.sort_values('Date')
            
            logger.info(f"Final DataFrame shape: {df.shape}")
            logger.info(f"Final columns: {df.columns.tolist()}")
            logger.info(f"Final few rows:\n{df.head()}")
            
            return df
            
        except Exception as e:
            logger.error(f"Error processing data: {str(e)}")
            return None
    
    def _save_data(self, df):
        """Save the processed data to CSV file"""
        try:
            if df is None or df.empty:
                logger.error("No data to save")
                return
                
            # Get the datasets directory
            datasets_dir = ensure_datasets_dir()
            
            # Save data
            file_path = datasets_dir / self.filename
            save_dataset(df, file_path, index=False)
            logger.info(f"Saved EU Electric Car Sales Share data to {file_path}")
            
        except Exception as e:
            logger.error(f"Error saving data: {str(e)}")
    
    def extract(self):
        """Main method to extract and process data"""
        try:
            logger.info("Starting EU Electric Car Sales Share data extraction")
            
            # Fetch data
            raw_data = self._fetch_data()
            
            # Process data
            df = self._process_data(raw_data)
            
            # Save data if we have valid data
            if df is not None and not df.empty:
                self._save_data(df)
                logger.info(f"Successfully extracted data up to {df.Date.max()}")
                return df
            else:
                logger.error("No valid data to save")
                return None
            
        except Exception as e:
            logger.error(f"Failed to extract EU Electric Car Sales Share data: {str(e)}")
            return None

def main():
    """Main function to run the extractor"""
    with track_run("eu_electric_car_sales") as stats:
        extractor = EUElectricCarSalesExtractor()
        df = extractor.extract()

        if df is not None and not df.empty:
            long = (
                df.melt(id_vars=["Date"], value_vars=["BEV", "PHEV", "Electric_and_Hybrid"],
                        var_name="metric", value_name="value")
                  .dropna(subset=["value"])
                  .assign(
                      date=lambda d: pd.to_datetime(d["Date"]).dt.date,
                      dims=lambda d: d["metric"].map(lambda m: {"metric": m}),
                  )
                  [["date", "value", "dims"]]
            )
            result = record_series(long, series_id="EU_ELECTRIC_CAR_SALES_SHARE",
                                   run_id=stats["run_id"])
            stats["rows_written"] += result.rows_written
            stats["rows_added"]   += result.rows_added
            stats["rows_revised"] += result.rows_revised

def run():
    main()

if __name__ == "__main__":
    main()