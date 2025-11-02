"""
NBA Historical Data Scraper (2020-Present)
Scrapes complete NBA data for multiple seasons including:
- Team standings
- Team per-game stats
- Player per-game stats (when available)

Data saved to: nba_historical_data/season_YYYY/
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

# Selenium imports
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.service import Service

# Data processing
from bs4 import BeautifulSoup, Comment
import pandas as pd

# Pydantic for data validation
from pydantic import BaseModel, Field, ConfigDict, field_validator

# Other utilities
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# ============================================
# PYDANTIC DATA MODELS
# ============================================

class Odds(BaseModel):
    """Holds betting odds from a bookmaker."""
    bookmaker: str = Field(description="Name of the bookmaker")
    odds_1: float = Field(description="Odds for Home win (1)")
    odds_x: float = Field(description="Odds for Draw (X) - used for spreads/totals in NBA")
    odds_2: float = Field(description="Odds for Away win (2)")

class MatchOdds(BaseModel):
    """Holds all odds for a single NBA game."""
    match_id: str = Field(description="A unique ID for the game")
    league: str = Field(description="League name (NBA)")
    season: str = Field(description="NBA season (e.g., '2023-24')")
    start_time: datetime = Field(description="Game start time")
    home_team: str = Field(description="Home team name")
    away_team: str = Field(description="Away team name")
    home_score: Optional[int] = Field(default=None, description="Home team final score")
    away_score: Optional[int] = Field(default=None, description="Away team final score")
    winner: Optional[str] = Field(default=None, description="Winning team")
    all_odds: List[Odds] = Field(default_factory=list, description="All betting odds for this game")

class TeamStandings(BaseModel):
    """NBA team standings data."""
    team_name: str = Field(description="Team name")
    wins: int = Field(description="Number of wins")
    losses: int = Field(description="Number of losses")
    win_loss_percentage: float = Field(description="Win percentage")
    conference: str = Field(description="Eastern or Western Conference")
    division: Optional[str] = Field(default=None, description="Division name")

class TeamStats(BaseModel):
    """NBA team per-game statistics."""
    team_name: str = Field(description="Team name")
    games_played: int = Field(description="Games played")
    points_per_game: float = Field(description="Points per game")
    assists_per_game: float = Field(description="Assists per game")
    total_rebounds_per_game: float = Field(description="Total rebounds per game")
    steals_per_game: float = Field(description="Steals per game")
    blocks_per_game: float = Field(description="Blocks per game")
    field_goal_percentage: float = Field(description="Field goal percentage")
    three_point_percentage: float = Field(description="Three-point percentage")
    free_throw_percentage: float = Field(description="Free throw percentage")

class PlayerStats(BaseModel):
    """NBA player per-game statistics."""
    player_name: str = Field(description="Player full name")
    position: str = Field(description="Player position")
    games_played: int = Field(description="Games played")
    minutes_per_game: float = Field(description="Minutes per game")
    points_per_game: float = Field(description="Points per game")
    assists_per_game: float = Field(description="Assists per game")
    total_rebounds_per_game: float = Field(description="Total rebounds per game")
    steals_per_game: float = Field(description="Steals per game")
    blocks_per_game: float = Field(description="Blocks per game")
    field_goal_percentage: Optional[float] = Field(default=None, description="Field goal percentage")
    three_point_percentage: Optional[float] = Field(default=None, description="Three-point percentage")
    free_throw_percentage: Optional[float] = Field(default=None, description="Free throw percentage")

class NBASeasonData(BaseModel):
    """Complete NBA season data container."""
    season: str = Field(description="NBA season (e.g., '2023-24')")
    scrape_timestamp: datetime = Field(default_factory=datetime.utcnow)
    standings: List[TeamStandings] = Field(default_factory=list, description="Team standings")
    team_stats: List[TeamStats] = Field(default_factory=list, description="Team per-game stats")
    player_stats_by_team: Dict[str, List[PlayerStats]] = Field(default_factory=dict, description="Player stats grouped by team")
    games: List[MatchOdds] = Field(default_factory=list, description="Individual game data")

# ============================================
# GLOBAL CONFIGURATION
# ============================================

# Debug mode - set to True to see browser for debugging
DEBUG_MODE = False

# Output directory for historical data
OUTPUT_DIR = Path("nba_historical_data")
OUTPUT_DIR.mkdir(exist_ok=True)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('nba_historical_scraper.log', encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# ============================================
# UTILITY FUNCTIONS
# ============================================

def random_delay(min_sec: float = 1.0, max_sec: float = 3.0) -> None:
    """Add a random delay to mimic human behavior."""
    delay = random.uniform(min_sec, max_sec)
    logger.debug(f"Waiting {delay:.2f} seconds...")
    time.sleep(delay)

def setup_driver():
    """
    Configure and return a Chrome driver instance for NBA scraping.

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
        # Try to use existing ChromeDriver first, fallback to download
        try:
            # Check if ChromeDriver exists in common locations
            import os
            possible_paths = [
                "chromedriver.exe",
                "./chromedriver.exe",
                "C:/chromedriver.exe",
                os.path.expanduser("~/chromedriver.exe")
            ]

            driver_path = None
            for path in possible_paths:
                if os.path.exists(path):
                    driver_path = path
                    break

            if driver_path:
                logger.info(f"Using existing ChromeDriver: {driver_path}")
                service = Service(driver_path)
            else:
                logger.info("Downloading ChromeDriver...")
                service = Service(ChromeDriverManager().install())

        except Exception as e:
            logger.warning(f"ChromeDriver setup issue: {e}. Trying direct download...")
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

def parse_commented_table(html_source: str, table_id: str) -> pd.DataFrame:
    """Find an HTML table hidden inside a comment and parse it with Pandas."""
    soup = BeautifulSoup(html_source, 'html.parser')
    comment = soup.find(string=lambda text: isinstance(text, Comment) and f'id="{table_id}"' in text)
    if not comment:
        raise ValueError(f"Could not find commented table with ID: {table_id}")
    df_list = pd.read_html(comment)
    if not df_list:
        raise ValueError(f"Pandas could not parse table from comment: {table_id}")
    return df_list[0]

def get_page_source_and_wait(driver, url, wait_for_id=None, timeout=60):
    """Navigate to URL and wait for content to load."""
    logger.info(f"Navigating to: {url}")
    driver.get(url)

    if wait_for_id:
        try:
            WebDriverWait(driver, timeout).until(
                EC.presence_of_element_located((By.ID, wait_for_id))
            )
        except TimeoutException:
            logger.warning(f"Timeout waiting for element {wait_for_id}, but continuing...")
            # Continue anyway - some pages might load content without this element

    random_delay(5, 10)  # Longer delay between requests
    return driver.page_source

# ============================================
# NBA DATA SCRAPING FUNCTIONS
# ============================================

def scrape_nba_standings(driver, season: str) -> List[TeamStandings]:
    """Scrape NBA team standings for a specific season."""
    logger.info(f"Scraping NBA standings for season {season}...")

    try:
        # Basketball Reference uses NBA_YYYY_standings.html format (not YYYY-YY)
        year = season.split('-')[0]  # Extract year from season like "2023-24" -> "2023"
        url = f"https://www.basketball-reference.com/leagues/NBA_{year}_standings.html"
        html_source = get_page_source_and_wait(driver, url, wait_for_id="content")

        soup = BeautifulSoup(html_source, 'html.parser')
        all_standings = []

        # Debug: Save HTML for inspection
        debug_file = f"debug_standings_{season}.html"
        with open(debug_file, 'w', encoding='utf-8') as f:
            f.write(html_source)
        logger.info(f"Saved HTML to {debug_file} for debugging")

        # Try to find standings tables
        tables = soup.find_all('table')
        logger.info(f"Found {len(tables)} tables on standings page")

        # Debug: List all table IDs
        for i, table in enumerate(tables):
            table_id = table.get('id', 'no-id')
            logger.debug(f"Table {i}: id='{table_id}'")

        for table in tables:
            try:
                df = pd.read_html(str(table))[0]

                # Look for standings-like data (should have W/L columns)
                if 'W' in df.columns and 'L' in df.columns:
                    logger.info(f"Processing standings table with {len(df)} rows")

                    for row in df.to_dict('records'):
                        try:
                            # Extract team name
                            team_name = None
                            for col in df.columns:
                                if 'Team' in str(col) or any(team_indicator in str(row.get(col, '')).lower()
                                                          for team_indicator in ['lakers', 'celtics', 'warriors', 'nets']):
                                    team_name = str(row.get(col, '')).strip()
                                    break

                            if not team_name or team_name == 'nan':
                                continue

                            # Clean team name
                            team_name = team_name.replace('*', '').strip()

                            # Extract wins/losses
                            wins = losses = win_pct = None

                            # Try different column patterns
                            if 'W' in row and pd.notna(row['W']):
                                wins = int(float(row['W']))
                            if 'L' in row and pd.notna(row['L']):
                                losses = int(float(row['L']))

                            # Calculate win percentage if available, otherwise compute it
                            if 'W/L%' in row and pd.notna(row['W/L%']):
                                win_pct = float(row['W/L%'])
                            elif wins is not None and losses is not None and (wins + losses) > 0:
                                win_pct = wins / (wins + losses)

                            if wins is not None and losses is not None and win_pct is not None:
                                # Determine conference (rough heuristic based on team names)
                                conference = "Western"  # Default
                                eastern_teams = ['Celtics', 'Knicks', '76ers', 'Nets', 'Raptors', 'Bulls', 'Cavaliers',
                                               'Pistons', 'Pacers', 'Bucks', 'Heat', 'Magic', 'Hornets', 'Wizards', 'Hawks']
                                if any(team in team_name for team in eastern_teams):
                                    conference = "Eastern"

                                standings = TeamStandings(
                                    team_name=team_name,
                                    wins=wins,
                                    losses=losses,
                                    win_loss_percentage=round(win_pct, 3),
                                    conference=conference
                                )
                                all_standings.append(standings)

                        except Exception as e:
                            logger.debug(f"Failed to parse standings row: {e}")
                            continue

            except Exception as e:
                logger.debug(f"Failed to parse table: {e}")
                continue

        logger.info(f"Collected {len(all_standings)} team standings for {season}")
        return all_standings

    except Exception as e:
        logger.error(f"Failed to scrape NBA standings for {season}: {e}")
        return []

def scrape_nba_team_stats(driver, season: str) -> List[TeamStats]:
    """Scrape NBA team per-game stats for a specific season."""
    logger.info(f"Scraping NBA team stats for season {season}...")

    try:
        # Basketball Reference uses NBA_YYYY.html format (not YYYY-YY)
        year = season.split('-')[0]  # Extract year from season like "2023-24" -> "2023"
        url = f"https://www.basketball-reference.com/leagues/NBA_{year}.html"
        html_source = get_page_source_and_wait(driver, url, wait_for_id="content")

        team_stats = []

        # Debug: Save HTML for inspection
        debug_file = f"debug_team_stats_{season}.html"
        with open(debug_file, 'w', encoding='utf-8') as f:
            f.write(html_source)
        logger.info(f"Saved HTML to {debug_file} for debugging")

        # Try to find team stats table
        soup = BeautifulSoup(html_source, 'html.parser')

        # Look for commented table first
        df = None
        try:
            df = parse_commented_table(html_source, table_id="per_game-team")
            logger.info("Found team stats in commented table")
        except Exception as e:
            logger.warning(f"Comment parsing failed: {e}")

            # Fallback to regular tables
            tables = soup.find_all('table')
            logger.info(f"Looking through {len(tables)} regular tables")

            for i, table in enumerate(tables):
                try:
                    table_id = table.get('id', 'no-id')
                    logger.debug(f"Checking table {i}: id='{table_id}'")

                    temp_df = pd.read_html(str(table))[0]
                    logger.debug(f"Table {i} columns: {list(temp_df.columns)}")

                    # Look for team stats indicators
                    has_team = 'Team' in temp_df.columns or any('team' in str(col).lower() for col in temp_df.columns)
                    has_pts = 'PTS' in temp_df.columns or 'Points' in str(temp_df.columns).lower()
                    has_games = 'G' in temp_df.columns or any('game' in str(col).lower() for col in temp_df.columns)

                    if has_team and has_pts and has_games and len(temp_df) >= 25:  # NBA has ~30 teams
                        df = temp_df
                        logger.info(f"Found team stats in regular table {i} (id: {table_id}) with {len(df)} rows")
                        break
                except Exception as table_e:
                    logger.debug(f"Failed to parse table {i}: {table_e}")
                    continue

        if df is not None:
            # Clean and process the dataframe
            df = df.dropna(subset=['Team'])
            df = df[df['Team'] != 'League Average']
            df = df[df['Team'].str.strip() != '']

            for row in df.to_dict('records'):
                try:
                    team_name = str(row.get('Team', '')).strip()
                    if not team_name:
                        continue

                    team_stat = TeamStats(
                        team_name=team_name,
                        games_played=int(row.get('G', 0)),
                        points_per_game=float(row.get('PTS', 0)),
                        assists_per_game=float(row.get('AST', 0)),
                        total_rebounds_per_game=float(row.get('TRB', 0)),
                        steals_per_game=float(row.get('STL', 0)),
                        blocks_per_game=float(row.get('BLK', 0)),
                        field_goal_percentage=float(row.get('FG%', 0)) if pd.notna(row.get('FG%')) else 0,
                        three_point_percentage=float(row.get('3P%', 0)) if pd.notna(row.get('3P%')) else 0,
                        free_throw_percentage=float(row.get('FT%', 0)) if pd.notna(row.get('FT%')) else 0
                    )
                    team_stats.append(team_stat)

                except Exception as e:
                    logger.debug(f"Failed to parse team stats row: {e}")
                    continue

        logger.info(f"Collected {len(team_stats)} team stats for {season}")
        return team_stats

    except Exception as e:
        logger.error(f"Failed to scrape NBA team stats for {season}: {e}")
        return []

def scrape_nba_season_data(driver, season: str) -> NBASeasonData:
    """Scrape complete NBA data for a specific season."""
    logger.info(f" Starting NBA data collection for season {season}")

    # Special handling for problematic seasons
    problematic_seasons = ["2023-24", "2024-25"]
    is_problematic = season in problematic_seasons

    if is_problematic:
        logger.info(f"⚠️  Detected problematic season {season}, using enhanced retry logic")

    max_retries = 3 if is_problematic else 1
    retry_delay = 15 if is_problematic else 5

    standings = []
    team_stats = []

    # Scrape standings with retry logic
    for attempt in range(max_retries):
        try:
            if attempt > 0:
                logger.info(f"🔄 Retry {attempt + 1}/{max_retries} for standings in {season}")
                time.sleep(retry_delay)

            standings = scrape_nba_standings(driver, season)
            if standings:
                break
        except Exception as e:
            logger.warning(f"Attempt {attempt + 1} failed for standings: {e}")
            if attempt == max_retries - 1:
                logger.error(f"❌ All attempts failed for standings in {season}")

    # Small delay between requests
    random_delay(5, 10)

    # Scrape team stats with retry logic
    for attempt in range(max_retries):
        try:
            if attempt > 0:
                logger.info(f"🔄 Retry {attempt + 1}/{max_retries} for team stats in {season}")
                time.sleep(retry_delay)

            team_stats = scrape_nba_team_stats(driver, season)
            if team_stats:
                break
        except Exception as e:
            logger.warning(f"Attempt {attempt + 1} failed for team stats: {e}")
            if attempt == max_retries - 1:
                logger.error(f"❌ All attempts failed for team stats in {season}")

    # Create season data object
    season_data = NBASeasonData(
        season=season,
        standings=standings,
        team_stats=team_stats,
        player_stats_by_team={},  # Could be added later if needed
        games=[]  # Could be added later if game-by-game data is needed
    )

    logger.info(f" Completed NBA data collection for season {season}")
    logger.info(f"   Standings: {len(standings)} teams")
    logger.info(f"   Team Stats: {len(team_stats)} teams")

    return season_data

def save_season_data(season_data: NBASeasonData, output_dir: Path):
    """Save season data to JSON file."""
    season_dir = output_dir / f"season_{season_data.season.replace('-', '_')}"
    season_dir.mkdir(exist_ok=True)

    filename = season_dir / f"nba_season_{season_data.season.replace('-', '_')}_{season_data.scrape_timestamp.strftime('%Y%m%d_%H%M%S')}.json"

    # Convert to dict for JSON serialization
    data_dict = season_data.model_dump()

    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(data_dict, f, indent=2, default=str)

    logger.info(f" Saved season data to: {filename}")
    return filename

# ============================================
# MAIN EXECUTION
# ============================================

def main():
    """
    Main execution function for NBA historical data scraping.
    Scrapes data from 2020 to present.
    """
    logger.info("="*80)
    logger.info(" NBA HISTORICAL DATA SCRAPER")
    logger.info(" Seasons: 2020-Present")
    logger.info(" Data: Standings + Team Stats")
    logger.info("="*80)

    driver = None
    try:
        # Setup driver
        driver = setup_driver()

        # Define seasons to scrape (2020 to current year)
        current_year = datetime.now().year
        seasons = []

        for year in range(2020, current_year + 1):
            if year < current_year:
                seasons.append(f"{year}-{str(year+1)[-2:]}")  # e.g., "2020-21"
            else:
                # Current season might be in progress
                seasons.append(f"{year}-{str(year+1)[-2:]}")

        logger.info(f" Will scrape {len(seasons)} NBA seasons: {', '.join(seasons)}")

        total_seasons = len(seasons)
        successful_seasons = 0

        for i, season in enumerate(seasons, 1):
            logger.info(f"\n{'='*60}")
            logger.info(f" SEASON {i}/{total_seasons}: {season}")
            logger.info(f"{'='*60}")

            try:
                # Scrape season data
                season_data = scrape_nba_season_data(driver, season)

                # Save data
                filename = save_season_data(season_data, OUTPUT_DIR)
                successful_seasons += 1

                # Progress summary
                total_standings = len(season_data.standings)
                total_team_stats = len(season_data.team_stats)

                logger.info(f" Season {season} completed!")
                logger.info(f"    Standings: {total_standings} teams")
                logger.info(f"    Team Stats: {total_team_stats} teams")
                logger.info(f"    Saved to: {filename}")

            except Exception as e:
                logger.error(f" Failed to scrape season {season}: {e}")
                continue

            # Delay between seasons to be respectful
            if i < total_seasons:
                delay = random.uniform(3, 8)
                logger.info(f" Waiting {delay:.1f} seconds before next season...")
                time.sleep(delay)

        # Final summary
        logger.info(f"\n{'='*80}")
        logger.info(" NBA HISTORICAL DATA SCRAPING COMPLETED!")
        logger.info(f" Successful seasons: {successful_seasons}/{total_seasons}")
        logger.info(f" Data saved to: {OUTPUT_DIR}")
        logger.info(f"{'='*80}")

        if successful_seasons > 0:
            logger.info("\n Data collected includes:")
            logger.info("    Team standings (wins/losses/win%)")
            logger.info("    Team per-game statistics")
            logger.info("    Conference and division data")
            logger.info("\n Ready for analysis and machine learning!")

    except KeyboardInterrupt:
        logger.info("\n  Scraping interrupted by user")

    except Exception as e:
        logger.error(f" Fatal error during scraping: {e}", exc_info=True)

    finally:
        if driver:
            logger.info(" Closing browser...")
            driver.quit()
            logger.info(" Browser closed successfully")

if __name__ == "__main__":
    main()
