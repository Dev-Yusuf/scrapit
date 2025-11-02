"""
Production-ready Python scraping script for football league tables from FBref.com
using Selenium, BeautifulSoup, and Pandas.
"""

import asyncio
import os
import sys
import codecs
import logging
import json
import datetime
from pathlib import Path
import pandas as pd
from dotenv import load_dotenv

# Selenium imports
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager

# BeautifulSoup imports
from bs4 import BeautifulSoup

# Import from web_scrapping.py
from web_scrapping import (
    LeagueTableData,
    LeagueTableEntry,
    FBREF_LEAGUES,
    get_country_pyramid,
    get_country_tier,
    get_all_tier1_leagues,
    get_all_countries,
    flatten_leagues
)

# Global setup
# Configure UTF-8 console encoding for Windows
if sys.platform == 'win32':
    sys.stdout = codecs.getwriter('utf-8')(sys.stdout.buffer, 'strict')
    sys.stderr = codecs.getwriter('utf-8')(sys.stderr.buffer, 'strict')

# Configure logger
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('scraper.log', encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# Load .env file
load_dotenv()

# Debug mode flag - set to False for headless operation
DEBUG_MODE = False

# Disable proxy - direct connection works better
USE_PROXY = False


def setup_driver():
    """
    Configure and return a Chrome WebDriver instance.
    
    Returns:
        webdriver.Chrome: Configured Chrome WebDriver instance
    """
    # Load PROXY_URL from .env
    proxy_url = os.getenv('PROXY_URL')
    
    # Configure Chrome options
    chrome_options = Options()
    
    # Add headless mode only if DEBUG_MODE is False
    if not DEBUG_MODE:
        chrome_options.add_argument('--headless')
        logger.info("Running in headless mode")
    else:
        logger.info("Running in DEBUG mode (browser visible)")
    
    chrome_options.add_argument('--no-sandbox')
    chrome_options.add_argument('--disable-dev-shm-usage')
    chrome_options.add_argument('--disable-blink-features=AutomationControlled')
    chrome_options.add_argument('user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')
    
    # Add proxy if configured (mask credentials in log)
    if proxy_url and USE_PROXY:
        logger.info("Using proxy: (Credentials hidden)")
        chrome_options.add_argument(f'--proxy-server={proxy_url}')
    elif proxy_url and not USE_PROXY:
        logger.info("Proxy configured but disabled for testing")
    
    # Create service using ChromeDriverManager
    service = Service(ChromeDriverManager().install())
    
    # Create and return driver
    driver = webdriver.Chrome(service=service, options=chrome_options)
    return driver


def scrape_league_table_fbref(url: str, league_name: str, season: str) -> dict:
    """
    Scrape league table data from FBref.com using Selenium.
    
    Args:
        url: URL to scrape
        league_name: Name of the league
        season: Season year (e.g., "2024-2025")
        
    Returns:
        dict: Validated league table data as dictionary
    """
    driver = None
    html_source = None
    
    try:
        # Setup driver
        driver = setup_driver()
        
        # Navigate to URL
        logger.info(f"Navigating to {url} for {league_name}")
        driver.get(url)
        
        # Wait for standings table to be present (max 30 seconds)
        wait = WebDriverWait(driver, 30)
        # FBref uses tables with class "stats_table"
        wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "table.stats_table")))
        
        # Log that page is loaded
        logger.info(f"Page loaded successfully for {league_name}")
        html_source = driver.page_source
        
    except Exception as e:
        logger.error(f"Error during scraping for {league_name}: {str(e)}")
        raise
    finally:
        # Always quit driver
        if driver:
            driver.quit()
            logger.debug(f"Driver closed for {league_name}")
    
    # Parsing with BeautifulSoup and pandas (after driver is closed)
    try:
        soup = BeautifulSoup(html_source, 'html.parser')
        
        # Find the standings table - FBref uses div with id containing "standings"
        standings_div = soup.find('div', id=lambda x: x and 'standings' in x.lower())
        
        if not standings_div:
            # Try to find any stats_table as fallback
            standings_table = soup.find('table', class_='stats_table')
        else:
            standings_table = standings_div.find('table', class_='stats_table')
        
        if standings_table is None:
            raise ValueError(f"Could not find standings table for {league_name}")
        
        # Parse table with pandas
        df_list = pd.read_html(str(standings_table))
        if not df_list:
            raise ValueError(f"No tables parsed for {league_name}")
        
        df = df_list[0]
        
        # FBref tables often have multi-level columns, flatten them
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = ['_'.join(col).strip() if col[1] else col[0] for col in df.columns.values]
        
        # Log available columns for debugging
        logger.info(f"Available columns: {list(df.columns)}")
        
        # Find the relevant columns (FBref structure may vary)
        # Typical columns: Squad (team), MP, W, D, L, GF, GA, GD, Pts
        col_mapping = {}
        for col in df.columns:
            col_lower = str(col).lower()
            # Be specific - only map 'squad', not any column with 'team'
            if col_lower == 'squad':
                col_mapping['team_name'] = col
            elif col_lower in ['mp', 'matches played', 'gp', 'games']:
                col_mapping['mp'] = col
            elif col_lower == 'w':
                col_mapping['wins'] = col
            elif col_lower == 'd':
                col_mapping['draws'] = col
            elif col_lower == 'l':
                col_mapping['losses'] = col
            elif col_lower == 'gf':
                col_mapping['gf'] = col
            elif col_lower == 'ga':
                col_mapping['ga'] = col
            elif col_lower == 'gd':
                col_mapping['gd'] = col
            elif col_lower in ['pts', 'points']:
                col_mapping['points'] = col
        
        # Check if we have all required columns
        required = ['team_name', 'mp', 'wins', 'draws', 'losses', 'gf', 'ga', 'gd', 'points']
        missing = [col for col in required if col not in col_mapping]
        
        if missing:
            logger.warning(f"Missing columns for {league_name}: {missing}")
            # Try alternate approach - use column positions
            if len(df.columns) >= 9:
                df_cleaned = df.iloc[:, :9].copy()
                df_cleaned.columns = ['position', 'team_name', 'mp', 'wins', 'draws', 'losses', 'gf', 'ga', 'gd', 'points'][:len(df_cleaned.columns)]
            else:
                raise ValueError(f"Cannot map columns for {league_name}. Available: {list(df.columns)}")
        else:
            # Rename columns based on mapping
            df_cleaned = df.rename(columns={v: k for k, v in col_mapping.items()})
        
        # Add position column if not present
        if 'position' not in df_cleaned.columns:
            df_cleaned.insert(0, 'position', range(1, len(df_cleaned) + 1))
        
        # Calculate GD if not present
        if 'gd' not in df_cleaned.columns:
            df_cleaned['gf'] = pd.to_numeric(df_cleaned['gf'], errors='coerce')
            df_cleaned['ga'] = pd.to_numeric(df_cleaned['ga'], errors='coerce')
            df_cleaned['gd'] = df_cleaned['gf'] - df_cleaned['ga']
        
        # Convert all numeric columns
        numeric_columns = ['position', 'mp', 'wins', 'draws', 'losses', 'gf', 'ga', 'gd', 'points']
        for col in numeric_columns:
            if col in df_cleaned.columns:
                df_cleaned[col] = pd.to_numeric(df_cleaned[col], errors='coerce')
        
        # Clean team names (remove any numbering or special chars)
        if 'team_name' in df_cleaned.columns:
            df_cleaned['team_name'] = df_cleaned['team_name'].astype(str).str.strip()
            # Remove row numbers if present
            df_cleaned['team_name'] = df_cleaned['team_name'].str.replace(r'^\d+\.?\s*', '', regex=True)
        
        # Drop rows with NaN in critical columns
        df_cleaned = df_cleaned.dropna(subset=['team_name', 'points'])
        
        # Select only required columns
        columns_to_keep = ['position', 'team_name', 'mp', 'wins', 'draws', 'losses', 'gf', 'ga', 'gd', 'points']
        df_cleaned = df_cleaned[[col for col in columns_to_keep if col in df_cleaned.columns]]
        
        # Convert to list of dictionaries
        standings_data = df_cleaned.to_dict('records')
        
        # Validate with LeagueTableData model
        validated_data = LeagueTableData(
            sport="Football",
            league=league_name,
            season=season,
            standings=standings_data
        )
        
        logger.info(f"Successfully scraped {league_name}: {len(standings_data)} teams")
        
        return validated_data.to_dict()
        
    except Exception as e:
        logger.error(f"Error parsing data for {league_name}: {str(e)}")
        raise


async def main():
    """
    Main execution function to orchestrate the scraping run.
    """
    # Load configuration from .env
    sports_base_url = os.getenv('SPORTS_BASE_URL', 'https://fbref.com/en/comps')
    current_season = os.getenv('SEASON', '2024-2025')
    
    # New pyramid structure configuration
    selected_countries = os.getenv('SELECTED_COUNTRIES')  # Comma-separated countries
    selected_leagues = os.getenv('SELECTED_LEAGUES')  # Comma-separated leagues
    scrape_tier = os.getenv('SCRAPE_TIER')  # Specific tier only
    
    logger.info(f"Starting FBref scraping run")
    logger.info(f"Season: {current_season}")
    
    # Build leagues to scrape based on configuration
    leagues_to_scrape = {}
    
    if selected_countries:
        # Scrape complete pyramid for specified countries
        country_list = [c.strip() for c in selected_countries.split(',')]
        logger.info(f"📍 Scraping pyramids for: {', '.join(country_list)}")
        
        for country in country_list:
            country_leagues = get_country_pyramid(country)
            for league_name, league_info in country_leagues.items():
                # Filter by tier if specified
                if scrape_tier and league_info.get('tier') != int(scrape_tier):
                    continue
                leagues_to_scrape[league_name] = {
                    **league_info,
                    'country': country
                }
                
        if scrape_tier:
            logger.info(f"🎯 Filtering to Tier {scrape_tier} only")
    
    elif selected_leagues:
        # Scrape only specific leagues
        selected_list = [league.strip() for league in selected_leagues.split(',')]
        logger.info(f"🎯 Scraping specific leagues: {', '.join(selected_list)}")
        
        flat_leagues = flatten_leagues()
        for league_name in selected_list:
            if league_name in flat_leagues:
                leagues_to_scrape[league_name] = flat_leagues[league_name]
            else:
                logger.warning(f"⚠️ League not found: {league_name}")
    
    else:
        # Default: scrape all tier 1 leagues
        logger.info("🌍 No specific selection - scraping all Tier 1 leagues worldwide")
        leagues_to_scrape = get_all_tier1_leagues()
    
    logger.info(f"📊 Total leagues to scrape: {len(leagues_to_scrape)}")
    
    # Create output directory if it doesn't exist
    output_dir = Path('output')
    output_dir.mkdir(exist_ok=True)
    
    # Track results
    successful_leagues = []
    failed_leagues = []
    
    # Loop through leagues
    for league_name, league_info in leagues_to_scrape.items():
        try:
            # Construct URL for FBref
            comp_id = league_info.get('competition_id')
            url_slug = league_info.get('url_slug')
            country = league_info.get('country', 'Unknown')
            tier = league_info.get('tier', 1)
            
            url = f"{sports_base_url}/{comp_id}/{url_slug}-Stats"
            
            logger.info(f"🏴 Scraping: {country} - {league_name} (Tier {tier})")
            
            # Run synchronous scraping function in thread pool
            result = await asyncio.to_thread(
                scrape_league_table_fbref,
                url,
                league_name,
                current_season
            )
            
            # Store result
            successful_leagues.append({
                'league': league_name,
                'country': country,
                'tier': tier,
                'url': url,
                'data': result
            })
            
            logger.info(f"✅ {country} - {league_name} (Tier {tier}): {len(result.get('standings', []))} teams")
            
        except Exception as e:
            logger.error(f"✗ Failed to scrape {league_name}: {str(e)}")
            failed_leagues.append({
                'league': league_name,
                'error': str(e)
            })
        
        # Be polite - sleep between leagues
        await asyncio.sleep(3)
    
    # Prepare final output
    output_data = {
        'timestamp': datetime.datetime.now().isoformat(),
        'season': current_season,
        'total_leagues': len(leagues_to_scrape),
        'successful': len(successful_leagues),
        'failed': len(failed_leagues),
        'successful_leagues': successful_leagues,
        'failed_leagues': failed_leagues
    }
    
    # Save to JSON file with timestamp
    timestamp_str = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    output_file = output_dir / f'fbref_standings_{timestamp_str}.json'
    
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output_data, f, indent=2, ensure_ascii=False)
    
    logger.info(f"\n{'='*60}")
    logger.info(f"SCRAPING SUMMARY")
    logger.info(f"{'='*60}")
    logger.info(f"Total leagues: {len(leagues_to_scrape)}")
    logger.info(f"Successful: {len(successful_leagues)}")
    logger.info(f"Failed: {len(failed_leagues)}")
    logger.info(f"Output file: {output_file}")
    logger.info(f"{'='*60}\n")
    
    if successful_leagues:
        print(f"\n✓ Successful leagues ({len(successful_leagues)}):")
        for item in successful_leagues:
            print(f"  • {item['league']} ({item['country']})")
    
    if failed_leagues:
        print(f"\n✗ Failed leagues ({len(failed_leagues)}):")
        for item in failed_leagues:
            print(f"  • {item['league']}")


if __name__ == "__main__":
    asyncio.run(main())
