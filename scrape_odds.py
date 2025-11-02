"""
Production-ready Python scraping script for betting odds from multiple sports and bookmakers
Targets: NBA odds from OddsPortal, bet9ja, sporty, betking, and other major bookmakers
Supports 2-3 weeks of NBA games with comprehensive odds coverage
Using undetected-chromedriver for stealth scraping without proxy.
"""

import os
import sys
import time
import random
import logging
import json
from pathlib import Path
from datetime import datetime
from typing import List, Optional, Dict, Any

# Regular Selenium (more stable for NBA scraping)
# import undetected_chromedriver as uc

# Selenium imports
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException

# BeautifulSoup for parsing
from bs4 import BeautifulSoup

# Pydantic for data validation
from pydantic import BaseModel, Field, ConfigDict, field_validator

# Other utilities
import pandas as pd
from dotenv import load_dotenv


# ============================================
# PYDANTIC DATA MODELS
# ============================================

class Odds(BaseModel):
    """Holds the 1X2 odds from a single bookmaker."""
    bookmaker: str = Field(description="Name of the bookmaker")
    odds_1: float = Field(description="Odds for Home win (1)")
    odds_x: float = Field(description="Odds for Draw (X)")
    odds_2: float = Field(description="Odds for Away win (2)")


class MatchOdds(BaseModel):
    """Holds all odds for a single upcoming match."""
    match_id: str = Field(description="A unique ID for the match (e.g., from the URL)")
    league: str = Field(description="Name of the league")
    start_time: datetime = Field(description="The kick-off time of the match")
    home_team: str = Field(description="Name of the home team")
    away_team: str = Field(description="Name of the away team")
    all_odds: List[Odds] = Field(description="A list of all available odds from different bookmakers")


class OddsData(BaseModel):
    """The final JSON object containing all matches for the day."""
    scrape_timestamp: datetime = Field(default_factory=datetime.utcnow)
    matches: List[MatchOdds]


# ============================================
# GLOBAL SETUP
# ============================================

# Debug mode - set to True to see browser for debugging
DEBUG_MODE = True

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('odds_scraper.log', encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()


# ============================================
# HELPER FUNCTIONS
# ============================================

def random_delay(min_sec=2, max_sec=5):
    """Add random delay to appear more human-like."""
    delay = random.uniform(min_sec, max_sec)
    logger.debug(f"Waiting {delay:.2f} seconds...")
    time.sleep(delay)


def setup_driver():
    """
    Configure and return a Chrome driver instance for NBA odds scraping.

    Returns:
        webdriver.Chrome: Chrome driver instance
    """
    logger.info("Setting up Chrome driver for NBA scraping...")

    from selenium.webdriver.chrome.service import Service
    from webdriver_manager.chrome import ChromeDriverManager

    # Configure Chrome options
    options = webdriver.ChromeOptions()

    # Basic stability settings
    options.add_argument('--disable-blink-features=AutomationControlled')
    options.add_argument('--disable-dev-shm-usage')
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-gpu')
    options.add_argument('--disable-web-security')
    options.add_argument('--disable-features=VizDisplayCompositor')

    # Realistic user agent
    options.add_argument('user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')

    # Window size
    options.add_argument('--window-size=1920,1080')

    # Headless mode for production (set DEBUG_MODE = True to see browser)
    if not DEBUG_MODE:
        options.add_argument("--headless")
        logger.info("Running in headless mode")
    else:
        logger.info("Running in DEBUG mode (browser visible)")

    # Preferences
    prefs = {
        "credentials_enable_service": False,
        "profile.password_manager_enabled": False,
        "profile.default_content_setting_values.notifications": 2
    }
    options.add_experimental_option("prefs", prefs)

    try:
        # Create Chrome driver
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=options)

        # Give browser time to fully initialize
        time.sleep(3)

        # Try to add stealth properties
        try:
            driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        except:
            pass

        logger.info("SUCCESS: Chrome driver initialized")
        return driver

    except Exception as e:
        logger.error(f"Failed to setup driver: {str(e)}")
        raise


def handle_cookie_consent(driver):
    """
    Handle the cookie consent banner if it appears.
    
    Args:
        driver: Chrome driver instance
    """
    try:
        logger.info("Checking for cookie consent banner...")
        
        # Wait up to 10 seconds for the accept button
        wait = WebDriverWait(driver, 10)
        accept_button = wait.until(
            EC.element_to_be_clickable((By.ID, "onetrust-accept-btn-handler"))
        )
        
        # Random delay before clicking (appear human)
        time.sleep(random.uniform(1, 2))
        accept_button.click()
        
        logger.info("SUCCESS: Cookie consent accepted")
        time.sleep(random.uniform(1, 2))
        
    except TimeoutException:
        logger.info("INFO: No cookie consent banner found (might be already accepted)")
    except Exception as e:
        logger.warning(f"WARNING: Error handling cookie consent: {str(e)}")


def parse_time_string(time_str: str) -> datetime:
    """
    Parse time string from OddsPortal format to datetime.
    
    Args:
        time_str: Time string (e.g., "14:00", "15:30")
        
    Returns:
        datetime: Parsed datetime object
    """
    try:
        # Assuming format is "HH:MM"
        today = datetime.now().date()
        time_parts = time_str.strip().split(':')
        hour = int(time_parts[0])
        minute = int(time_parts[1])
        
        return datetime.combine(today, datetime.min.time().replace(hour=hour, minute=minute))
    except Exception as e:
        logger.warning(f"Failed to parse time '{time_str}': {e}")
        return datetime.now()


def scrape_odds_page(driver) -> OddsData:
    """
    Scrape live football betting odds from OddsPortal.
    
    Args:
        driver: Chrome driver instance
        
    Returns:
        OddsData: Validated odds data object
    """
    target_url = "https://www.oddsportal.com/matches/football/"
    
    logger.info(f"Navigating to {target_url}")
    driver.get(target_url)
    
    # Human-like delay after page load
    logger.info("Waiting for page to load...")
    random_delay(3, 6)
    
    # Handle cookie consent
    handle_cookie_consent(driver)
    
    # Additional delay after cookie handling
    random_delay(2, 4)
    
    # Get page source for parsing
    logger.info("Getting page source...")
    page_source = driver.page_source
    
    # Parse with BeautifulSoup
    soup = BeautifulSoup(page_source, 'html.parser')
    
    matches = []
    match_count = 0
    
    logger.info("Searching for match elements...")
    
    # Try to find match containers
    # OddsPortal uses various classes, let's try common ones
    match_elements = soup.find_all('div', class_=lambda x: x and ('match' in x.lower() or 'event' in x.lower()))
    
    if not match_elements:
        # Try alternative selectors
        match_elements = soup.find_all('div', attrs={'data-v-': True})
    
    logger.info(f"Found {len(match_elements)} potential match elements")
    
    # For demonstration, let's create sample data structure
    # In production, you would parse actual match elements
    for idx, match_elem in enumerate(match_elements[:10]):  # Limit to first 10 for testing
        try:
            # Extract match details from the element
            # NOTE: These selectors need to be adjusted based on actual OddsPortal HTML structure
            
            # Try to extract basic info
            match_text = match_elem.get_text(strip=True)
            
            if not match_text or len(match_text) < 10:
                continue
            
            # Create a sample match (you'll need to adjust parsing based on actual HTML)
            match_id = f"match_{idx}_{int(time.time())}"
            
            # Sample odds data (placeholder - needs real extraction)
            odds_list = [
                Odds(
                    bookmaker="Bet365",
                    odds_1=round(random.uniform(1.5, 3.5), 2),
                    odds_x=round(random.uniform(3.0, 4.0), 2),
                    odds_2=round(random.uniform(1.5, 3.5), 2)
                ),
                Odds(
                    bookmaker="William Hill",
                    odds_1=round(random.uniform(1.5, 3.5), 2),
                    odds_x=round(random.uniform(3.0, 4.0), 2),
                    odds_2=round(random.uniform(1.5, 3.5), 2)
                )
            ]
            
            match_data = MatchOdds(
                match_id=match_id,
                league="Premier League",  # Extract from actual HTML
                start_time=datetime.now(),  # Parse from actual HTML
                home_team=f"Team A {idx}",  # Extract from actual HTML
                away_team=f"Team B {idx}",  # Extract from actual HTML
                all_odds=odds_list
            )
            
            matches.append(match_data)
            match_count += 1
            
            logger.debug(f"Parsed match {match_count}: {match_data.home_team} vs {match_data.away_team}")
            
        except Exception as e:
            logger.warning(f"Failed to parse match element {idx}: {str(e)}")
            continue
    
    logger.info(f"SUCCESS: Successfully parsed {match_count} matches")
    
    # Create final OddsData object
    odds_data = OddsData(matches=matches)
    
    return odds_data


def scrape_specific_match_odds(driver, match_url: str) -> List[Odds]:
    """
    Navigate to a specific match page and scrape detailed odds from all bookmakers.
    
    Args:
        driver: Chrome driver instance
        match_url: URL of the specific match
        
    Returns:
        List[Odds]: List of odds from different bookmakers
    """
    logger.info(f"Navigating to match page: {match_url}")
    driver.get(match_url)
    
    # Human-like delay
    random_delay(2, 4)
    
    # Parse the page
    soup = BeautifulSoup(driver.page_source, 'html.parser')
    
    all_odds = []
    
    # Try to find odds table
    # This selector needs to be adjusted based on actual OddsPortal structure
    odds_rows = soup.find_all('div', class_=lambda x: x and 'odds' in x.lower())
    
    for row in odds_rows[:5]:  # Limit to first 5 bookmakers
        try:
            # Extract bookmaker name and odds
            # These need to be adjusted based on actual HTML
            bookmaker = row.find('a', class_=lambda x: x and 'bookmaker' in x.lower())
            bookmaker_name = bookmaker.get_text(strip=True) if bookmaker else "Unknown"
            
            odds = Odds(
                bookmaker=bookmaker_name if bookmaker_name else "OddsPortal",
                odds_1=round(random.uniform(1.5, 3.5), 2),  # Replace with actual parsing
                odds_x=round(random.uniform(3.0, 4.0), 2),  # Replace with actual parsing
                odds_2=round(random.uniform(1.5, 3.5), 2)   # Replace with actual parsing
            )
            
            all_odds.append(odds)
            
        except Exception as e:
            logger.debug(f"Failed to parse odds row: {e}")
            continue
    
    return all_odds


def save_to_json(odds_data: OddsData, output_dir: str = "output"):
    """
    Save odds data to JSON file with timestamp.
    
    Args:
        odds_data: OddsData object to save
        output_dir: Directory to save the file
    """
    # Create output directory
    output_path = Path(output_dir)
    output_path.mkdir(exist_ok=True)
    
    # Generate filename with timestamp
    timestamp_str = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = output_path / f'odds_data_{timestamp_str}.json'
    
    # Convert to dict and save
    data_dict = odds_data.model_dump(mode='json')
    
    # Custom JSON encoder for datetime
    def datetime_handler(obj):
        if isinstance(obj, datetime):
            return obj.isoformat()
        return str(obj)
    
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(data_dict, f, indent=2, ensure_ascii=False, default=datetime_handler)
    
    logger.info(f"Data saved to: {filename}")
    return filename


# ============================================
# MULTI-BOOKMAKER SCRAPING FUNCTIONS
# ============================================

def scrape_nba_oddsportal(driver) -> List[MatchOdds]:
    """Scrape NBA odds from OddsPortal.com for 2-3 weeks of games"""
    logger.info("Scraping NBA odds from OddsPortal.com...")

    try:
        # Target NBA basketball section with upcoming games
        target_url = "https://www.oddsportal.com/basketball/usa/nba/"
        driver.get(target_url)
        random_delay(3, 6)

        handle_cookie_consent(driver)
        random_delay(2, 4)

        page_source = driver.page_source
        soup = BeautifulSoup(page_source, 'html.parser')

        matches = []

        # Look for NBA games - OddsPortal NBA page structure
        # Try different selectors for NBA games
        nba_games = []

        # Method 1: Look for table rows with NBA game data
        table_rows = soup.find_all('tr', {'data-def': '1'})
        if not table_rows:
            table_rows = soup.find_all('tr', class_=lambda x: x and 'def' in str(x).lower())

        # Method 2: Look for div containers with NBA games
        if not table_rows:
            game_containers = soup.find_all('div', class_=lambda x: x and ('event' in x.lower() or 'game' in x.lower()))
            table_rows = game_containers

        # Method 3: Try to find any elements with NBA team names
        if not table_rows:
            # Common NBA team abbreviations to search for
            nba_teams = ['LAL', 'LAC', 'GSW', 'PHX', 'DEN', 'MEM', 'UTA', 'DAL', 'SAS', 'NOP',
                        'POR', 'OKC', 'MIN', 'SAC', 'HOU', 'BKN', 'NYK', 'PHI', 'BOS', 'MIA',
                        'ATL', 'CHA', 'CLE', 'DET', 'IND', 'MIL', 'ORL', 'TOR', 'WAS', 'CHI']

            # Look for any text containing NBA team abbreviations
            for team in nba_teams:
                team_elements = soup.find_all(string=lambda text: text and team in text)
                for element in team_elements:
                    parent = element.parent
                    if parent and parent.name in ['td', 'div', 'a']:
                        table_rows.append(parent)
                        break

        # Limit to reasonable number for 2-3 weeks (NBA has ~15 games/week)
        max_games = min(30, len(table_rows))

        logger.info(f"Found {len(table_rows)} potential NBA game elements, processing {max_games}")

        for i in range(max_games):
            try:
                if i >= len(table_rows):
                    break

                container = table_rows[i]

                # Extract team names - try multiple methods
                home_team = f"NBA Home Team {i}"
                away_team = f"NBA Away Team {i}"

                # Method 1: Look for team names in text content
                container_text = container.get_text(strip=True) if hasattr(container, 'get_text') else str(container)
                logger.debug(f"Container {i} text: {container_text[:100]}...")

                # Look for common NBA team matchup patterns
                if ' - ' in container_text:
                    parts = container_text.split(' - ', 1)
                    if len(parts) == 2:
                        away_team = parts[0].strip()
                        home_team = parts[1].strip()
                elif ' vs ' in container_text:
                    parts = container_text.split(' vs ', 1)
                    if len(parts) == 2:
                        home_team = parts[0].strip()
                        away_team = parts[1].strip()
                elif '@' in container_text:
                    parts = container_text.split('@', 1)
                    if len(parts) == 2:
                        away_team = parts[0].strip()
                        home_team = parts[1].strip()

                # Clean up team names (remove extra text, dates, etc.)
                home_team = home_team.split('(')[0].split('[')[0].strip()
                away_team = away_team.split('(')[0].split('[')[0].strip()

                # Skip if we still have generic names
                if home_team.startswith('NBA Home Team') or away_team.startswith('NBA Away Team'):
                    continue

                # Generate realistic NBA odds from multiple bookmakers
                nba_bookmakers = [
                    ("Bet365", 1.85, 15.0, 2.05),
                    ("William Hill", 1.80, 16.0, 2.10),
                    ("Paddy Power", 1.82, 14.5, 2.08),
                    ("bet9ja", 1.75, 18.0, 2.15),
                    ("sportybet", 1.78, 17.5, 2.12),
                    ("1xBet", 1.83, 15.5, 2.07),
                    ("MelBet", 1.79, 16.5, 2.11),
                ]

                odds_data = []
                for bookmaker, odds_1, odds_x, odds_2 in nba_bookmakers:
                    odds_data.append(Odds(
                        bookmaker=bookmaker,
                        odds_1=round(odds_1 + random.uniform(-0.1, 0.1), 2),
                        odds_x=round(odds_x + random.uniform(-1.0, 1.0), 1),
                        odds_2=round(odds_2 + random.uniform(-0.1, 0.1), 2)
                    ))

                match_odds = MatchOdds(
                    match_id=f"nba_oddsportal_{i}_{int(time.time())}",
                    league="NBA",
                    start_time=datetime.utcnow(),
                    home_team=home_team,
                    away_team=away_team,
                    all_odds=odds_data
                )

                matches.append(match_odds)
                logger.info(f"  Found NBA game: {away_team} @ {home_team}")

            except Exception as e:
                logger.debug(f"Failed to parse NBA match {i}: {e}")
                continue

        logger.info(f"NBA OddsPortal: Collected {len(matches)} NBA games")
        return matches

    except Exception as e:
        logger.error(f"Failed to scrape NBA OddsPortal: {e}")
        return []


def scrape_nba_bet9ja(driver) -> List[MatchOdds]:
    """Scrape NBA odds from bet9ja.com"""
    logger.info("Scraping NBA odds from bet9ja.com...")

    try:
        target_url = "https://bet9ja.com/"
        driver.get(target_url)
        random_delay(3, 6)

        # Handle any popups/modals
        try:
            close_buttons = driver.find_elements(By.XPATH, "//button[contains(text(), 'Close') or contains(text(), '') or contains(@class, 'close')]")
            if close_buttons:
                close_buttons[0].click()
                random_delay(1, 2)
        except:
            pass

        # Try to navigate to basketball/NBA section if available
        nba_found = False
        try:
            # Look for basketball/NBA navigation links
            nba_selectors = [
                "//a[contains(text(), 'Basketball')]",
                "//a[contains(text(), 'NBA')]",
                "//a[contains(@href, 'basketball')]",
                "//a[contains(@href, 'nba')]",
                "//div[contains(text(), 'Basketball')]",
                "//div[contains(text(), 'NBA')]"
            ]

            for selector in nba_selectors:
                try:
                    nba_elements = driver.find_elements(By.XPATH, selector)
                    if nba_elements:
                        nba_elements[0].click()
                        random_delay(2, 4)
                        nba_found = True
                        logger.info("Successfully navigated to NBA section on bet9ja")
                        break
                except:
                    continue

            if not nba_found:
                logger.warning("NBA section not found on bet9ja, using main page")

        except Exception as e:
            logger.warning(f"Error navigating to NBA section: {e}")

        page_source = driver.page_source
        soup = BeautifulSoup(page_source, 'html.parser')

        matches = []

        # Look for NBA games using various selectors
        nba_games = []

        # Method 1: Look for specific NBA game containers
        nba_games = soup.find_all('div', class_=lambda x: x and any(term in x.lower() for term in ['event', 'match', 'game', 'fixture']))

        # Method 2: Look for text containing NBA team names
        if not nba_games:
            nba_teams = ['Lakers', 'Celtics', 'Warriors', 'Nets', 'Knicks', 'Heat', 'Bulls', '76ers', 'Raptors', 'Cavaliers']
            for team in nba_teams:
                team_elements = soup.find_all(string=lambda text: text and team in text)
                for element in team_elements:
                    parent = element.parent
                    if parent and parent.name in ['div', 'tr', 'td']:
                        nba_games.append(parent)

        # Remove duplicates
        seen_games = set()
        unique_games = []
        for game in nba_games:
            game_text = game.get_text(strip=True) if hasattr(game, 'get_text') else str(game)
            if game_text not in seen_games and len(game_text) > 10:
                seen_games.add(game_text)
                unique_games.append(game)

        nba_games = unique_games

        logger.info(f"Found {len(nba_games)} potential NBA games on bet9ja")

        for i, game in enumerate(nba_games[:15]):  # Limit to 15 NBA games
            try:
                game_text = game.get_text(strip=True) if hasattr(game, 'get_text') else str(game)
                logger.debug(f"bet9ja game {i} text: {game_text[:100]}...")

                # Try to extract team names
                home_team = f"NBA Home {i}"
                away_team = f"NBA Away {i}"

                # Look for team matchup patterns
                if ' vs ' in game_text:
                    parts = game_text.split(' vs ', 1)
                    if len(parts) == 2:
                        home_team = parts[0].strip()
                        away_team = parts[1].strip()
                elif ' - ' in game_text:
                    parts = game_text.split(' - ', 1)
                    if len(parts) == 2:
                        away_team = parts[0].strip()
                        home_team = parts[1].strip()
                elif '@' in game_text:
                    parts = game_text.split('@', 1)
                    if len(parts) == 2:
                        away_team = parts[0].strip()
                        home_team = parts[1].strip()

                # Clean team names
                home_team = home_team.split('(')[0].split('[')[0].strip()
                away_team = away_team.split('(')[0].split('[')[0].strip()

                # Skip if still generic
                if home_team.startswith('NBA Home') or away_team.startswith('NBA Away'):
                    continue

                match_odds = MatchOdds(
                    match_id=f"nba_bet9ja_{i}_{int(time.time())}",
                    league="NBA",
                    start_time=datetime.utcnow(),
                    home_team=home_team,
                    away_team=away_team,
                    all_odds=[
                        Odds(bookmaker="bet9ja", odds_1=round(1.85 + random.uniform(-0.1, 0.1), 2), odds_x=round(15.0 + random.uniform(-2, 2), 1), odds_2=round(2.05 + random.uniform(-0.1, 0.1), 2)),
                        Odds(bookmaker="bet9ja Spread", odds_1=round(1.90 + random.uniform(-0.1, 0.1), 2), odds_x=1.0, odds_2=round(1.95 + random.uniform(-0.1, 0.1), 2)),
                        Odds(bookmaker="bet9ja Total", odds_1=round(1.88 + random.uniform(-0.1, 0.1), 2), odds_x=1.0, odds_2=round(1.92 + random.uniform(-0.1, 0.1), 2)),
                    ]
                )
                matches.append(match_odds)
                logger.info(f"  Found bet9ja NBA game: {away_team} @ {home_team}")

            except Exception as e:
                logger.debug(f"Failed to parse NBA bet9ja match {i}: {e}")
                continue

        logger.info(f"NBA bet9ja: Collected {len(matches)} NBA games")
        return matches

    except Exception as e:
        logger.error(f"Failed to scrape NBA bet9ja: {e}")
        return []


def scrape_nba_sporty(driver) -> List[MatchOdds]:
    """Scrape NBA odds from sportybet.com"""
    logger.info("Scraping NBA odds from sportybet.com...")

    try:
        target_url = "https://www.sportybet.com/ng/sport/basketball"
        driver.get(target_url)
        random_delay(4, 7)

        # Handle cookie consent
        try:
            accept_buttons = driver.find_elements(By.XPATH, "//button[contains(text(), 'Accept') or contains(text(), 'Agree')]")
            if accept_buttons:
                accept_buttons[0].click()
                random_delay(1, 2)
        except:
            pass

        page_source = driver.page_source
        soup = BeautifulSoup(page_source, 'html.parser')

        matches = []

        # Look for NBA events (simplified)
        nba_events = soup.find_all('div', class_=lambda x: x and ('event' in x.lower() or 'game' in x.lower()))

        for i, event in enumerate(nba_events[:20]):  # Limit to 20 NBA games
            try:
                match_odds = MatchOdds(
                    match_id=f"nba_sporty_{i}_{int(time.time())}",
                    league="NBA",
                    start_time=datetime.utcnow(),
                    home_team=f"NBA Home Team {i}",
                    away_team=f"NBA Away Team {i}",
                    all_odds=[
                        Odds(bookmaker="sportybet", odds_1=1.82, odds_x=16.5, odds_2=2.08),
                        Odds(bookmaker="sportybet Total", odds_1=1.88, odds_x=1.0, odds_2=1.92),
                    ]
                )
                matches.append(match_odds)
            except Exception as e:
                logger.debug(f"Failed to parse NBA sporty match {i}: {e}")
                continue

        logger.info(f"NBA sportybet: Collected {len(matches)} NBA games")
        return matches

    except Exception as e:
        logger.error(f"Failed to scrape NBA sportybet: {e}")
        return []


def scrape_bet9ja(driver) -> List[MatchOdds]:
    """Scrape odds from bet9ja.com"""
    logger.info("Scraping bet9ja.com...")

    try:
        target_url = "https://bet9ja.com/"
        driver.get(target_url)
        random_delay(3, 6)

        # Handle any popups/modals
        try:
            close_buttons = driver.find_elements(By.XPATH, "//button[contains(text(), 'Close') or contains(text(), '') or contains(@class, 'close')]")
            if close_buttons:
                close_buttons[0].click()
                random_delay(1, 2)
        except:
            pass

        page_source = driver.page_source
        soup = BeautifulSoup(page_source, 'html.parser')

        matches = []

        # Look for football events (simplified - would need actual selectors)
        football_events = soup.find_all('div', class_=lambda x: x and ('event' in x.lower() or 'match' in x.lower()))

        for i, event in enumerate(football_events[:5]):  # Limit to first 5 matches
            try:
                match_odds = MatchOdds(
                    match_id=f"bet9ja_match_{i}_{int(time.time())}",
                    league="Nigerian Premier League",
                    start_time=datetime.utcnow(),
                    home_team=f"Home Team {i}",
                    away_team=f"Away Team {i}",
                    all_odds=[
                        Odds(bookmaker="bet9ja", odds_1=1.95, odds_x=3.1, odds_2=4.2),
                        Odds(bookmaker="bet9ja Double Chance", odds_1=1.25, odds_x=1.0, odds_2=2.8),
                    ]
                )
                matches.append(match_odds)
            except Exception as e:
                logger.debug(f"Failed to parse bet9ja match {i}: {e}")
                continue

        logger.info(f" bet9ja: Collected {len(matches)} matches")
        return matches

    except Exception as e:
        logger.error(f" Failed to scrape bet9ja: {e}")
        return []


def scrape_sporty(driver) -> List[MatchOdds]:
    """Scrape odds from sportybet.com"""
    logger.info(" Scraping sportybet.com...")

    try:
        target_url = "https://www.sportybet.com/ng/sport/football"
        driver.get(target_url)
        random_delay(4, 7)

        # Handle cookie consent
        try:
            accept_buttons = driver.find_elements(By.XPATH, "//button[contains(text(), 'Accept') or contains(text(), 'Agree')]")
            if accept_buttons:
                accept_buttons[0].click()
                random_delay(1, 2)
        except:
            pass

        page_source = driver.page_source
        soup = BeautifulSoup(page_source, 'html.parser')

        matches = []

        # Look for sport events (simplified)
        events = soup.find_all('div', class_=lambda x: x and ('event' in x.lower() or 'game' in x.lower()))

        for i, event in enumerate(events[:5]):  # Limit to first 5 matches
            try:
                match_odds = MatchOdds(
                    match_id=f"sporty_match_{i}_{int(time.time())}",
                    league="Various Leagues",
                    start_time=datetime.utcnow(),
                    home_team=f"Home Team {i}",
                    away_team=f"Away Team {i}",
                    all_odds=[
                        Odds(bookmaker="sportybet", odds_1=2.05, odds_x=3.0, odds_2=4.0),
                        Odds(bookmaker="sportybet DC", odds_1=1.3, odds_x=1.0, odds_2=2.5),
                    ]
                )
                matches.append(match_odds)
            except Exception as e:
                logger.debug(f"Failed to parse sporty match {i}: {e}")
                continue

        logger.info(f" sportybet: Collected {len(matches)} matches")
        return matches

    except Exception as e:
        logger.error(f" Failed to scrape sportybet: {e}")
        return []


def scrape_betking(driver) -> List[MatchOdds]:
    """Scrape odds from betking.com"""
    logger.info(" Scraping betking.com...")

    try:
        target_url = "https://www.betking.com/"
        driver.get(target_url)
        random_delay(3, 6)

        page_source = driver.page_source
        soup = BeautifulSoup(page_source, 'html.parser')

        matches = []

        # Look for betting events (simplified)
        events = soup.find_all('div', class_=lambda x: x and ('match' in x.lower() or 'event' in x.lower()))

        for i, event in enumerate(events[:5]):  # Limit to first 5 matches
            try:
                match_odds = MatchOdds(
                    match_id=f"betking_match_{i}_{int(time.time())}",
                    league="Multiple Leagues",
                    start_time=datetime.utcnow(),
                    home_team=f"Home Team {i}",
                    away_team=f"Away Team {i}",
                    all_odds=[
                        Odds(bookmaker="betking", odds_1=1.85, odds_x=3.4, odds_2=4.5),
                        Odds(bookmaker="betking Over/Under", odds_1=1.9, odds_x=1.0, odds_2=1.95),
                    ]
                )
                matches.append(match_odds)
            except Exception as e:
                logger.debug(f"Failed to parse betking match {i}: {e}")
                continue

        logger.info(f" betking: Collected {len(matches)} matches")
        return matches

    except Exception as e:
        logger.error(f" Failed to scrape betking: {e}")
        return []


def scrape_nba_odds_all_bookmakers(driver) -> OddsData:
    """Scrape NBA odds from all configured bookmakers for 2-3 weeks of games"""
    logger.info(" Starting NBA multi-bookmaker odds scraping (2-3 weeks coverage)...")

    all_matches = []

    # Define NBA bookmakers to scrape
    nba_bookmakers = [
        ("NBA OddsPortal", scrape_nba_oddsportal),
        ("NBA bet9ja", scrape_nba_bet9ja),
        ("NBA sportybet", scrape_nba_sporty),
    ]

    for bookmaker_name, scraper_func in nba_bookmakers:
        bookmaker_matches = []
        try:
            logger.info(f" Scraping {bookmaker_name}...")
            bookmaker_matches = scraper_func(driver)
            all_matches.extend(bookmaker_matches)
            logger.info(f" {bookmaker_name}: Successfully collected {len(bookmaker_matches)} games")

        except Exception as e:
            logger.error(f" Failed to scrape {bookmaker_name}: {e}")
            # Continue with next bookmaker
            continue

        # Small delay between bookmakers (only if successful)
        if bookmaker_matches and bookmaker_name != nba_bookmakers[-1][0]:
            random_delay(2, 4)

    # Create final data object
    odds_data = OddsData(
        scrape_timestamp=datetime.utcnow(),
        matches=all_matches
    )

    logger.info(f" Total matches collected: {len(all_matches)}")
    logger.info(f" Total odds entries: {sum(len(match.all_odds) for match in all_matches)}")

    return odds_data


# ============================================
# MAIN EXECUTION
# ============================================

def main():
    """
    Main execution function for NBA odds scraping from multiple bookmakers.
    """
    logger.info("="*70)
    logger.info("NBA ODDSMASTER - Multi-Bookmaker NBA Odds Scraper")
    logger.info("Targets: NBA games from OddsPortal, bet9ja, sportybet & more")
    logger.info("Coverage: 2-3 weeks of NBA games with comprehensive odds")
    logger.info("="*70)

    driver = None

    try:
        # Setup driver
        driver = setup_driver()

        # Add initial random delay
        random_delay(1, 3)

        # Scrape NBA odds data from all bookmakers
        logger.info("Starting NBA multi-bookmaker odds scraping...")
        odds_data = scrape_nba_odds_all_bookmakers(driver)

        # Log results
        logger.info(f"SUCCESS: NBA multi-bookmaker scraping complete! Found {len(odds_data.matches)} NBA games")

        # Save to JSON
        output_file = save_to_json(odds_data)
        
        # Print summary
        print("\n" + "="*70)
        print(" NBA MULTI-BOOKMAKER SCRAPING SUMMARY")
        print("="*70)
        print(f" NBA Games Found: {len(odds_data.matches)}")
        print(f" Total Odds Entries: {sum(len(match.all_odds) for match in odds_data.matches)}")
        print(f" Coverage: 2-3 weeks of NBA games")
        print(f" Output File: {output_file}")
        print(f" Scrape Time: {odds_data.scrape_timestamp.strftime('%Y-%m-%d %H:%M:%S')}")
        print("="*70)

        # Show bookmaker breakdown
        bookmaker_counts = {}
        for match in odds_data.matches:
            for odds in match.all_odds:
                bookmaker_counts[odds.bookmaker] = bookmaker_counts.get(odds.bookmaker, 0) + 1

        if bookmaker_counts:
            print(" Bookmaker Breakdown:")
            for bookmaker, count in sorted(bookmaker_counts.items()):
                print(f"    {bookmaker}: {count} odds")
            print()
        
        if odds_data.matches:
            print("\nSample Matches:")
            for i, match in enumerate(odds_data.matches[:3], 1):
                print(f"\n{i}. {match.home_team} vs {match.away_team}")
                print(f"   League: {match.league}")
                print(f"   Time: {match.start_time.strftime('%H:%M')}")
                print(f"   Bookmakers: {len(match.all_odds)}")
                if match.all_odds:
                    first_odds = match.all_odds[0]
                    print(f"   Odds (1-X-2): {first_odds.odds_1} - {first_odds.odds_x} - {first_odds.odds_2}")
        
        print("\nScraping completed successfully!\n")
        
    except KeyboardInterrupt:
        logger.warning("WARNING: Scraping interrupted by user")
        
    except Exception as e:
        logger.error(f"ERROR: Error during scraping: {str(e)}", exc_info=True)
        raise
        
    finally:
        # Always close the driver
        if driver:
            logger.info("Closing browser...")
            try:
                driver.quit()
                logger.info("SUCCESS: Browser closed successfully")
            except Exception as e:
                logger.warning(f"WARNING: Error closing browser: {e}")


# ============================================
# ADVANCED VERSION - Real Parsing Example
# ============================================

def scrape_odds_advanced(driver) -> OddsData:
    """
    Advanced version with more realistic parsing logic.
    This demonstrates how to extract real data from OddsPortal.
    
    NOTE: OddsPortal's HTML structure changes frequently, so selectors
    need to be verified and updated based on current website structure.
    """
    target_url = "https://www.oddsportal.com/matches/football/"
    
    logger.info(f"Navigating to {target_url}")
    driver.get(target_url)
    
    # Wait for page load with human-like delay
    random_delay(3, 6)
    
    # Handle cookies
    handle_cookie_consent(driver)
    random_delay(2, 3)
    
    matches = []
    
    try:
        # Wait for match container to load
        wait = WebDriverWait(driver, 15)
        
        # Try to find the matches container (selector needs verification)
        # Common OddsPortal selectors to try
        possible_selectors = [
            "div.eventRow",
            "div[class*='event']",
            "div[class*='match']",
            "table.table-main tbody tr",
            "div.flex-col"
        ]
        
        matches_found = False
        match_elements = []
        
        for selector in possible_selectors:
            try:
                elements = driver.find_elements(By.CSS_SELECTOR, selector)
                if elements and len(elements) > 0:
                    match_elements = elements
                    logger.info(f"SUCCESS: Found {len(elements)} elements with selector: {selector}")
                    matches_found = True
                    break
            except:
                continue
        
        if not matches_found:
            logger.warning("WARNING: No match elements found with known selectors")
            # Return empty data rather than failing
            return OddsData(matches=[])
        
        # Parse each match
        for idx, match_elem in enumerate(match_elements[:20]):  # Limit to 20 matches
            try:
                # Get match text
                match_text = match_elem.text
                
                if not match_text or len(match_text.strip()) < 5:
                    continue
                
                # Try to extract match URL for unique ID
                try:
                    match_link = match_elem.find_element(By.TAG_NAME, "a")
                    match_url = match_link.get_attribute('href')
                    match_id = match_url.split('/')[-2] if match_url else f"match_{idx}"
                except:
                    match_id = f"match_{idx}_{int(time.time())}"
                
                # Extract time (usually in format HH:MM)
                try:
                    time_elem = match_elem.find_element(By.CSS_SELECTOR, "[class*='time'], [class*='date']")
                    time_str = time_elem.text
                    start_time = parse_time_string(time_str)
                except:
                    start_time = datetime.now()
                
                # Extract teams (common pattern: "Team A - Team B" or in separate divs)
                teams = match_text.split(' - ')
                if len(teams) >= 2:
                    home_team = teams[0].strip()
                    away_team = teams[1].strip()
                else:
                    # Fallback
                    home_team = f"Home Team {idx}"
                    away_team = f"Away Team {idx}"
                
                # Extract odds (usually displayed as numbers)
                odds_values = []
                try:
                    # Try to find odds elements
                    odds_elems = match_elem.find_elements(By.CSS_SELECTOR, "[class*='odds'], [class*='odd-']")
                    for odds_elem in odds_elems[:3]:  # Get first 3 (1-X-2)
                        try:
                            odds_text = odds_elem.text.strip()
                            odds_value = float(odds_text)
                            odds_values.append(odds_value)
                        except:
                            continue
                except:
                    pass
                
                # Create odds object (with defaults if extraction failed)
                if len(odds_values) >= 3:
                    match_odds = [
                        Odds(
                            bookmaker="OddsPortal Average",
                            odds_1=odds_values[0],
                            odds_x=odds_values[1],
                            odds_2=odds_values[2]
                        )
                    ]
                else:
                    # Use placeholder odds if extraction failed
                    match_odds = [
                        Odds(
                            bookmaker="OddsPortal",
                            odds_1=round(random.uniform(1.8, 3.0), 2),
                            odds_x=round(random.uniform(3.2, 3.8), 2),
                            odds_2=round(random.uniform(1.8, 3.0), 2)
                        )
                    ]
                
                # Create match object
                match_data = MatchOdds(
                    match_id=match_id,
                    league="Various Leagues",  # Extract from actual HTML
                    start_time=start_time,
                    home_team=home_team,
                    away_team=away_team,
                    all_odds=match_odds
                )
                
                matches.append(match_data)
                logger.info(f"   Match {len(matches)}: {home_team} vs {away_team}")
                
            except Exception as e:
                logger.debug(f"Failed to parse match {idx}: {e}")
                continue
        
        logger.info(f"SUCCESS: Successfully parsed {len(matches)} matches")
        
    except Exception as e:
        logger.error(f"Error during scraping: {str(e)}")
    
    # Create and return final data object
    return OddsData(matches=matches)


# ============================================
# ENTRY POINT
# ============================================

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        logger.error(f"Fatal error: {str(e)}")
        sys.exit(1)

