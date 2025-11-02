"""
Production-ready NBA stats scraper for basketball-reference.com
Deep scraping: Team standings, team stats, and all player stats (30 teams)
Uses Selenium with webdriver-manager for reliable scraping with stealth features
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

# Regular Selenium with webdriver-manager (fallback)
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from webdriver_manager.chrome import ChromeDriverManager

# BeautifulSoup for parsing (especially HTML comments!)
from bs4 import BeautifulSoup, Comment

# Pandas for table parsing
import pandas as pd

# Pydantic for data validation
from pydantic import BaseModel, Field, ConfigDict, field_validator

# Utilities
from dotenv import load_dotenv


# ============================================
# PYDANTIC DATA MODELS
# ============================================

class PlayerStats(BaseModel):
    """Model for Player Per-Game Stats."""
    model_config = ConfigDict(populate_by_name=True)
    
    player_name: str = Field(alias="Player")
    position: str = Field(alias="Pos", default="")
    age: Optional[int] = Field(alias="Age", default=None)
    games_played: int = Field(alias="G", default=0)
    games_started: Optional[int] = Field(alias="GS", default=None)
    minutes_per_game: float = Field(alias="MP", default=0.0)
    points_per_game: float = Field(alias="PTS", default=0.0)
    assists_per_game: float = Field(alias="AST", default=0.0)
    total_rebounds_per_game: float = Field(alias="TRB", default=0.0)
    steals_per_game: float = Field(alias="STL", default=0.0)
    blocks_per_game: float = Field(alias="BLK", default=0.0)
    field_goal_percentage: Optional[float] = Field(alias="FG%", default=None)
    three_point_percentage: Optional[float] = Field(alias="3P%", default=None)
    free_throw_percentage: Optional[float] = Field(alias="FT%", default=None)


class TeamStandings(BaseModel):
    """Model for Team Standings."""
    model_config = ConfigDict(populate_by_name=True)
    
    team_name: str = Field(alias="Team")
    wins: int = Field(alias="W")
    losses: int = Field(alias="L")
    win_loss_percentage: float = Field(alias="W/L%")
    conference: str  # East or West


class TeamStats(BaseModel):
    """Model for Team Per-Game Stats."""
    model_config = ConfigDict(populate_by_name=True)
    
    team_name: str = Field(alias="Team")
    games: int = Field(alias="G", default=0)
    points_per_game: float = Field(alias="PTS", default=0.0)
    assists_per_game: float = Field(alias="AST", default=0.0)
    total_rebounds_per_game: float = Field(alias="TRB", default=0.0)
    steals_per_game: float = Field(alias="STL", default=0.0)
    blocks_per_game: float = Field(alias="BLK", default=0.0)
    field_goal_percentage: float = Field(alias="FG%", default=0.0)
    three_point_percentage: float = Field(alias="3P%", default=0.0)
    free_throw_percentage: float = Field(alias="FT%", default=0.0)


class NBAData(BaseModel):
    """Main container for all NBA data."""
    scrape_timestamp: datetime = Field(default_factory=datetime.utcnow)
    season: str
    standings: List[TeamStandings]
    team_stats: List[TeamStats]
    player_stats_by_team: Dict[str, List[PlayerStats]]


# ============================================
# GLOBAL SETUP
# ============================================

load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('nba_scraper.log', encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# Configuration
OUTPUT_DIR = Path("output")
OUTPUT_DIR.mkdir(exist_ok=True)

CURRENT_SEASON = os.getenv('NBA_SEASON', '2024')
BASE_URL = "https://www.basketball-reference.com"

# Debug mode - set to True to see browser
DEBUG_MODE = True


# ============================================
# HELPER FUNCTIONS
# ============================================

def random_delay(min_sec=3, max_sec=7):
    """Add random delay to mimic human behavior."""
    delay = random.uniform(min_sec, max_sec)
    logger.debug(f"Sleeping for {delay:.2f} seconds...")
    time.sleep(delay)


def setup_driver():
    """
    Setup undetected Chrome driver for stealth scraping.
    
    Returns:
        uc.Chrome: Undetected Chrome driver instance
    """
    logger.info("Setting up Chrome driver with stealth features...")

    options = Options()
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument("--disable-web-security")
    options.add_argument("--disable-features=VizDisplayCompositor")
    options.add_argument("--dns-prefetch-disable")
    options.add_argument("--disable-background-timer-throttling")
    options.add_argument("--disable-renderer-backgrounding")
    options.add_argument("--disable-backgrounding-occluded-windows")
    options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
    
    # Headless mode for production (set DEBUG_MODE = True to see browser)
    if not DEBUG_MODE:
        options.add_argument("--headless")
        logger.info("Running in headless mode")
    else:
        logger.info("Running in DEBUG mode (browser visible)")
    
    try:
        # Use webdriver-manager to automatically manage ChromeDriver
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=options)

        # Give browser time to initialize
        time.sleep(2)

        # Try to hide webdriver property (stealth mode)
        try:
            driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        except Exception:
            pass  # Not critical if this fails

        logger.info("SUCCESS: Chrome driver initialized with stealth mode")
        return driver
        
    except Exception as e:
        logger.error(f"Failed to setup driver: {str(e)}")
        raise


def get_page_source_and_wait(driver, url, wait_for_id):
    """
    Navigate to URL, wait for element, and return page source.
    
    Args:
        driver: Chrome driver instance
        url: Target URL
        wait_for_id: Element ID to wait for
        
    Returns:
        str: Page source HTML
    """
    logger.info(f"Navigating to: {url}")
    driver.get(url)
    
    try:
        # Wait for main content
        WebDriverWait(driver, 20).until(
            EC.presence_of_element_located((By.ID, "content"))
        )
        
        # Wait for specific element (might be a div wrapper around commented table)
        if wait_for_id:
            WebDriverWait(driver, 20).until(
                EC.presence_of_element_located((By.ID, wait_for_id))
            )
        
        logger.info("Page loaded successfully")
        
        # Human-like delay
        random_delay(3, 7)
        
        return driver.page_source
        
    except TimeoutException as e:
        logger.error(f"Timeout waiting for element {wait_for_id}: {e}")
        raise


def parse_commented_table(html_source: str, table_id: str) -> pd.DataFrame:
    """
    CRITICAL FUNCTION: Parse tables hidden in HTML comments.
    Basketball-Reference hides tables in comments to prevent scraping!
    
    Args:
        html_source: Full page HTML source
        table_id: ID of the table to find
        
    Returns:
        pd.DataFrame: Parsed table data
    """
    logger.info(f"Searching for commented table: {table_id}")
    
    soup = BeautifulSoup(html_source, 'html.parser')
    
    # Find the HTML comment containing our table
    comments = soup.find_all(string=lambda text: isinstance(text, Comment))
    
    target_comment = None
    for comment in comments:
        if f'id="{table_id}"' in comment:
            target_comment = comment
            break
    
    if not target_comment:
        raise ValueError(f"Could not find commented table with ID: {table_id}")
    
    logger.info(f"Found commented table: {table_id}")
    
    # Parse the comment text with pandas
    df_list = pd.read_html(str(target_comment))
    
    if not df_list:
        raise ValueError(f"Pandas could not parse table from comment: {table_id}")
    
    df = df_list[0]
    
    # Handle multi-level column headers (basketball-reference uses them)
    if isinstance(df.columns, pd.MultiIndex):
        # Flatten multi-level columns
        df.columns = ['_'.join(col).strip() if col[1] else col[0] for col in df.columns.values]
    
    logger.info(f"Table parsed successfully: {len(df)} rows, {len(df.columns)} columns")
    
    return df


# ============================================
# SCRAPING FUNCTIONS
# ============================================

def scrape_standings(driver) -> List[TeamStandings]:
    """
    Scrape NBA team standings (East and West conferences).
    
    Args:
        driver: Chrome driver instance
        
    Returns:
        List[TeamStandings]: All team standings
    """
    url = f"{BASE_URL}/leagues/NBA_{CURRENT_SEASON}_standings.html"
    
    logger.info("="*60)
    logger.info("SCRAPING TEAM STANDINGS")
    logger.info("="*60)
    
    # Try to wait for the standings element, but don't fail if it doesn't exist
    try:
        html_source = get_page_source_and_wait(driver, url, wait_for_id="all_confs_standings_E")
        logger.info("Found expected element 'all_confs_standings_E'")
    except Exception as e:
        logger.warning(f"Element 'all_confs_standings_E' not found: {e}. Continuing anyway...")
        # Just get the page source without waiting
        driver.get(url)
        time.sleep(2)  # Give page time to load
        html_source = driver.page_source
        logger.info("Got page source without element wait")
    
    all_standings = []
    
    # Parse Eastern Conference
    logger.info("Parsing Eastern Conference standings...")
    try:
        df_east = parse_commented_table(html_source, table_id="confs_standings_E")
    except Exception as e:
        logger.warning(f"Comment parsing failed for East: {e}. Trying regular table parsing...")
        # Fallback: try to find regular tables on the page
        soup = BeautifulSoup(html_source, 'html.parser')
        tables = soup.find_all('table')
        df_east = None
        for table in tables:
            try:
                df = pd.read_html(str(table))[0]
                if 'W/L%' in df.columns and len(df) > 5:  # Likely a standings table
                    df_east = df
                    break
            except:
                continue
        if df_east is None:
            raise ValueError("Could not find Eastern Conference standings table")

    # Clean the DataFrame - filter out non-data rows
    df_east = df_east[df_east.apply(lambda row: str(row.get('W/L%', '')).replace('.', '').isdigit() if pd.notna(row.get('W/L%')) else False, axis=1)]

    # Handle different column names - some tables use "Eastern Conference" instead of "Team"
    if 'Eastern Conference' in df_east.columns:
        df_east = df_east.rename(columns={'Eastern Conference': 'Team'})
    elif 'Team' not in df_east.columns:
        # Try to find any column that might contain team names
        for col in df_east.columns:
            if any(keyword in col.lower() for keyword in ['team', 'eastern', 'western']):
                df_east = df_east.rename(columns={col: 'Team'})
                break

    # Remove playoff seed numbers from team names
    if 'Team' in df_east.columns:
        df_east['Team'] = df_east['Team'].astype(str).str.replace(r'\s*\(\d+\)\s*$', '', regex=True).str.strip()

    # Convert to dict records
    for row in df_east.to_dict('records'):
        row['conference'] = 'East'
        all_standings.append(TeamStandings(**row))

    logger.info(f"SUCCESS: Parsed {len(all_standings)} Eastern Conference teams")
    
    # Parse Western Conference
    logger.info("Parsing Western Conference standings...")
    try:
        df_west = parse_commented_table(html_source, table_id="confs_standings_W")
    except Exception as e:
        logger.warning(f"Comment parsing failed for West: {e}. Trying regular table parsing...")
        # Fallback: try to find second table
        soup = BeautifulSoup(html_source, 'html.parser')
        tables = soup.find_all('table')
        df_west = None
        table_count = 0
        for table in tables:
            try:
                df = pd.read_html(str(table))[0]
                if 'W/L%' in df.columns and len(df) > 5:  # Likely a standings table
                    table_count += 1
                    if table_count == 2:  # Second standings table
                        df_west = df
                        break
            except:
                continue
        if df_west is None:
            raise ValueError("Could not find Western Conference standings table")

    # Clean the DataFrame - filter out non-data rows
    df_west = df_west[df_west.apply(lambda row: str(row.get('W/L%', '')).replace('.', '').isdigit() if pd.notna(row.get('W/L%')) else False, axis=1)]

    # Handle different column names - some tables use "Western Conference" instead of "Team"
    if 'Western Conference' in df_west.columns:
        df_west = df_west.rename(columns={'Western Conference': 'Team'})
    elif 'Team' not in df_west.columns:
        # Try to find any column that might contain team names
        for col in df_west.columns:
            if any(keyword in col.lower() for keyword in ['team', 'eastern', 'western']):
                df_west = df_west.rename(columns={col: 'Team'})
                break

    # Remove playoff seed numbers from team names
    if 'Team' in df_west.columns:
        df_west['Team'] = df_west['Team'].astype(str).str.replace(r'\s*\(\d+\)\s*$', '', regex=True).str.strip()

    # Convert to dict records
    west_count = 0
    for row in df_west.to_dict('records'):
        row['conference'] = 'West'
        all_standings.append(TeamStandings(**row))
        west_count += 1

    logger.info(f"SUCCESS: Parsed {west_count} Western Conference teams")
    
    logger.info(f"Total standings collected: {len(all_standings)} teams")
    
    return all_standings


def scrape_team_stats(driver) -> tuple[List[TeamStats], Dict[str, str]]:
    """
    Scrape league-wide team per-game stats.
    Also extracts team URLs for player scraping.
    
    Args:
        driver: Chrome driver instance
        
    Returns:
        tuple: (List of TeamStats, Dict of team URLs)
    """
    url = f"{BASE_URL}/leagues/NBA_{CURRENT_SEASON}.html"

    logger.info("="*60)
    logger.info("SCRAPING TEAM PER-GAME STATS")
    logger.info("="*60)

    # Try to wait for the specific table wrapper, fallback to general content
    try:
        html_source = get_page_source_and_wait(driver, url, wait_for_id="all_per_game-team")
    except Exception as e:
        logger.warning(f"Could not find 'all_per_game-team': {e}. Trying general content...")
        html_source = get_page_source_and_wait(driver, url, wait_for_id="content")
    
    # Parse team stats from commented table
    logger.info("Parsing team per-game stats from HTML comments...")
    try:
        df = parse_commented_table(html_source, table_id="per_game-team")
    except Exception as e:
        logger.warning(f"Comment parsing failed: {e}. Trying regular table parsing...")
        # Fallback: try to find regular tables on the page
        soup = BeautifulSoup(html_source, 'html.parser')
        tables = soup.find_all('table')
        df = None
        for table in tables:
            try:
                temp_df = pd.read_html(str(table))[0]
                if 'Team' in temp_df.columns and 'PTS' in temp_df.columns and len(temp_df) > 10:  # Likely team stats table
                    df = temp_df
                    break
            except:
                continue
        if df is None:
            raise ValueError("Could not find team per-game stats table")
    
    # Clean DataFrame
    df = df.dropna(subset=['Team'])
    df = df[df['Team'] != 'League Average']
    df = df[df['Team'].str.strip() != '']
    
    # Remove asterisks from team names (playoff indicators)
    df['Team'] = df['Team'].astype(str).str.replace(r'\*', '', regex=True).str.strip()
    
    # Convert to TeamStats objects
    team_stats = []
    for row in df.to_dict('records'):
        try:
            team_stats.append(TeamStats(**row))
        except Exception as e:
            logger.warning(f"Failed to parse team stat row: {e}")
            continue
    
    logger.info(f"SUCCESS: Parsed stats for {len(team_stats)} teams")
    
    # Extract team URLs for player scraping
    logger.info("Extracting team URLs for player stat scraping...")
    team_urls = {}

    soup = BeautifulSoup(html_source, 'html.parser')

    # Find the actual table (not in comment) to get links
    table = soup.find('table', id='per_game-team')

    if not table:
        # Try to find it in the full page
        logger.warning("Table not found directly, searching in full HTML...")
        # Parse from comment for links
        comment_html = None
        for comment in soup.find_all(string=lambda text: isinstance(text, Comment)):
            if 'id="per_game-team"' in comment:
                comment_html = BeautifulSoup(str(comment), 'html.parser')
                table = comment_html.find('table', id='per_game-team')
                break

    if table:
        logger.info(f"Found table with {len(table.find_all('tr'))} rows")
        tbody = table.find('tbody')
        if tbody:
            row_count = 0
            for row in tbody.find_all('tr'):
                row_count += 1
                # Try multiple ways to find team links
                team_cell = None

                # Method 1: Look for data-stat="team"
                team_cell = row.find('td', {'data-stat': 'team'})

                # Method 2: Look for data-stat="team_name"
                if not team_cell:
                    team_cell = row.find('td', {'data-stat': 'team_name'})

                # Method 3: Look for any td with a link that contains team-like text
                if not team_cell:
                    for td in row.find_all('td'):
                        link = td.find('a')
                        if link and link.get('href'):
                            href = link['href']
                            text = link.text.strip()
                            # Check if this looks like a team link
                            if ('/teams/' in href or '/team/' in href) and len(text) > 2:
                                team_cell = td
                                break

                if team_cell:
                    link = team_cell.find('a')
                    if link and link.get('href'):
                        team_name = link.text.strip()
                        # Clean team name (remove asterisks, extra spaces)
                        team_name = team_name.replace('*', '').strip()
                        team_url = f"{BASE_URL}{link['href']}"
                        if team_name and team_url:
                            team_urls[team_name] = team_url
                            logger.debug(f"Found team URL: {team_name} -> {team_url}")

            logger.info(f"Processed {row_count} table rows, found {len(team_urls)} team URLs")
        else:
            logger.warning("No tbody found in table")
    else:
        logger.warning("No table found for URL extraction")

    logger.info(f"Found {len(team_urls)} team URLs")

    # If we couldn't extract URLs, try to construct them manually
    if len(team_urls) == 0:
        logger.warning("No team URLs found - constructing manually from team names...")
        team_abbreviations = {
            'Boston Celtics': 'BOS',
            'Brooklyn Nets': 'BRK',
            'New York Knicks': 'NYK',
            'Philadelphia 76ers': 'PHI',
            'Toronto Raptors': 'TOR',
            'Chicago Bulls': 'CHI',
            'Cleveland Cavaliers': 'CLE',
            'Detroit Pistons': 'DET',
            'Indiana Pacers': 'IND',
            'Milwaukee Bucks': 'MIL',
            'Atlanta Hawks': 'ATL',
            'Charlotte Hornets': 'CHO',
            'Miami Heat': 'MIA',
            'Orlando Magic': 'ORL',
            'Washington Wizards': 'WAS',
            'Dallas Mavericks': 'DAL',
            'Denver Nuggets': 'DEN',
            'Golden State Warriors': 'GSW',
            'Houston Rockets': 'HOU',
            'LA Clippers': 'LAC',
            'Los Angeles Lakers': 'LAL',
            'Memphis Grizzlies': 'MEM',
            'New Orleans Pelicans': 'NOP',
            'Oklahoma City Thunder': 'OKC',
            'Phoenix Suns': 'PHO',
            'Portland Trail Blazers': 'POR',
            'Sacramento Kings': 'SAC',
            'San Antonio Spurs': 'SAS',
            'Utah Jazz': 'UTA',
            'Minnesota Timberwolves': 'MIN'
        }

        for team_stat in team_stats:
            team_name = team_stat.team_name.replace('*', '').strip()
            if team_name in team_abbreviations:
                abbr = team_abbreviations[team_name]
                team_url = f"{BASE_URL}/teams/{abbr}/{CURRENT_SEASON}.html"
                team_urls[team_name] = team_url

        logger.info(f"Constructed {len(team_urls)} team URLs manually")

    return team_stats, team_urls


def scrape_all_player_stats(driver, team_urls: Dict[str, str]) -> Dict[str, List[PlayerStats]]:
    """
    Loop through all 30 NBA teams and scrape player per-game stats.
    
    Args:
        driver: Chrome driver instance
        team_urls: Dictionary of team names to URLs
        
    Returns:
        Dict[str, List[PlayerStats]]: Player stats organized by team
    """
    logger.info("="*60)
    logger.info(f"SCRAPING PLAYER STATS FOR {len(team_urls)} TEAMS")
    logger.info("="*60)
    
    all_player_stats = {}
    successful_teams = 0
    failed_teams = 0
    
    for idx, (team_name, url) in enumerate(team_urls.items(), 1):
        try:
            logger.info(f"[{idx}/{len(team_urls)}] Scraping: {team_name}")

            # Try to wait for player stats table, fallback to general content
            try:
                html_source = get_page_source_and_wait(driver, url, wait_for_id="all_per_game")
            except Exception as e:
                logger.warning(f"Could not find 'all_per_game' for {team_name}: {e}. Using general content...")
                html_source = get_page_source_and_wait(driver, url, wait_for_id="content")
            
            # Parse player stats table from HTML comment
            try:
                df = parse_commented_table(html_source, table_id="per_game")
            except Exception as e:
                logger.warning(f"Comment parsing failed for {team_name}: {e}. Trying regular table parsing...")
                # Fallback: try to find regular tables on the page
                soup = BeautifulSoup(html_source, 'html.parser')
                tables = soup.find_all('table')
                df = None
                for table in tables:
                    try:
                        temp_df = pd.read_html(str(table))[0]
                        if 'Player' in temp_df.columns and 'PTS' in temp_df.columns and len(temp_df) > 5:  # Likely player stats table
                            df = temp_df
                            break
                    except:
                        continue
                if df is None:
                    raise ValueError(f"Could not find player stats table for {team_name}")

            # Clean DataFrame
            df = df.dropna(subset=['Player'])
            df = df[df['Player'].str.strip() != '']
            df = df[df['Player'] != 'Player']  # Remove header rows
            
            # Fill NaN values (players with 0 attempts have NaN percentages)
            df = df.fillna(0.0)
            
            # Convert to PlayerStats objects
            player_list = []
            for row_dict in df.to_dict('records'):
                try:
                    player_list.append(PlayerStats(**row_dict))
                except Exception as e:
                    logger.debug(f"Failed to parse player row for {team_name}: {e}")
                    continue
            
            all_player_stats[team_name] = player_list
            successful_teams += 1
            
            logger.info(f"  SUCCESS: {len(player_list)} players from {team_name}")
            
        except Exception as e:
            logger.error(f"  FAILED: Could not scrape {team_name}: {e}")
            all_player_stats[team_name] = []
            failed_teams += 1
        
        # Don't delay after the last team
        if idx < len(team_urls):
            random_delay(3, 7)
    
    logger.info(f"\nPlayer Stats Summary: {successful_teams} teams successful, {failed_teams} failed")
    
    return all_player_stats


# ============================================
# MAIN EXECUTION
# ============================================

def main():
    """
    Main execution function for NBA deep scraper.
    """
    logger.info("="*60)
    logger.info("NBA DEEP SCRAPER - Basketball-Reference.com")
    logger.info(f"Season: {CURRENT_SEASON}")
    logger.info("="*60)
    
    driver = None
    
    try:
        # Setup driver
        driver = setup_driver()
        
        # Initial delay
        random_delay(2, 4)
        
        # Step 1: Scrape team standings
        logger.info("\nSTEP 1/3: Scraping team standings...")
        standings = scrape_standings(driver)
        logger.info(f"Collected standings for {len(standings)} teams\n")
        
        # Step 2: Scrape team stats
        logger.info("STEP 2/3: Scraping team per-game stats...")
        team_stats, team_urls = scrape_team_stats(driver)
        logger.info(f"Collected stats for {len(team_stats)} teams")
        logger.info(f"Found {len(team_urls)} team URLs for player scraping\n")
        
        # Step 3: Scrape all player stats (30 teams!)
        logger.info("STEP 3/3: Scraping player stats for all teams...")
        logger.info(f"This will scrape {len(team_urls)} team pages...")
        player_stats = scrape_all_player_stats(driver, team_urls)
        
        # Calculate total players
        total_players = sum(len(players) for players in player_stats.values())
        logger.info(f"Total players scraped: {total_players}\n")
        
        # Combine into final Pydantic model
        logger.info("="*60)
        logger.info("VALIDATING AND SAVING DATA")
        logger.info("="*60)
        
        final_data = NBAData(
            season=CURRENT_SEASON,
            standings=standings,
            team_stats=team_stats,
            player_stats_by_team=player_stats
        )
        
        # Save to JSON file
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = OUTPUT_DIR / f"nba_deep_stats_{timestamp}.json"
        
        with open(filename, 'w', encoding='utf-8') as f:
            f.write(final_data.model_dump_json(indent=2))
        
        logger.info(f"Data saved to: {filename}")
        
        # Print summary
        print("\n" + "="*60)
        print("NBA SCRAPING COMPLETE - SUMMARY")
        print("="*60)
        print(f"Season: {CURRENT_SEASON}")
        print(f"Teams (Standings): {len(standings)}")
        print(f"Teams (Stats): {len(team_stats)}")
        print(f"Teams with Player Data: {len([t for t in player_stats.values() if t])}")
        print(f"Total Players: {total_players}")
        print(f"Output File: {filename}")
        print(f"File Size: {filename.stat().st_size / 1024:.2f} KB")
        print("="*60)
        
        # Show sample data
        if standings:
            print("\nSample Standings (Top 3 East):")
            for i, team in enumerate([s for s in standings if s.conference == 'East'][:3], 1):
                print(f"  {i}. {team.team_name}: {team.wins}-{team.losses} ({team.win_loss_percentage:.3f})")
        
        if team_stats:
            print("\nTop Scoring Teams:")
            sorted_teams = sorted(team_stats, key=lambda x: x.points_per_game, reverse=True)[:3]
            for i, team in enumerate(sorted_teams, 1):
                print(f"  {i}. {team.team_name}: {team.points_per_game:.1f} PPG")
        
        print("\n" + "="*60)
        print("SUCCESS: All NBA data scraped and validated!")
        print("="*60 + "\n")
        
    except KeyboardInterrupt:
        logger.warning("Scraping interrupted by user")
        
    except Exception as e:
        logger.error(f"Fatal error during scraping: {str(e)}", exc_info=True)
        raise
        
    finally:
        # Always close the driver
        if driver:
            logger.info("Closing browser...")
            try:
                driver.quit()
                logger.info("Browser closed successfully")
            except Exception as e:
                logger.warning(f"Error closing browser: {e}")


# ============================================
# ENTRY POINT
# ============================================

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        logger.error(f"Script failed: {str(e)}")
        sys.exit(1)

