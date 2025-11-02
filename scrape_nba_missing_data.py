"""
NBA Missing Data Scraper
Fixes missing data for specific seasons that failed in the main scraper.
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

# Load environment variables
from dotenv import load_dotenv
load_dotenv()

# ============================================
# PYDANTIC DATA MODELS (same as main scraper)
# ============================================

class Odds(BaseModel):
    bookmaker: str = Field(description="Name of the bookmaker")
    odds_1: float = Field(description="Odds for Home win (1)")
    odds_x: float = Field(description="Odds for Draw (X) - used for spreads/totals in NBA")
    odds_2: float = Field(description="Odds for Away win (2)")

class MatchOdds(BaseModel):
    match_id: str = Field(description="A unique ID for the game")
    league: str = Field(description="League name (NBA)")
    season: str = Field(description="NBA season (e.g., '2023-24')")
    start_time: datetime = Field(description="Game start time")
    home_team: str = Field(description="Home team name")
    away_team: str = Field(description="Away team name")
    home_score: Optional[int] = Field(default=None, description="Home team final score")
    away_score: Optional[int] = Field(default=None, description="Away team final score")
    winner: Optional[str] = Field(description="Winning team")
    all_odds: List[Odds] = Field(default_factory=list, description="All betting odds for this game")

class TeamStandings(BaseModel):
    team_name: str = Field(description="Team name")
    wins: int = Field(description="Number of wins")
    losses: int = Field(description="Number of losses")
    win_loss_percentage: float = Field(description="Win percentage")
    conference: str = Field(description="Eastern or Western Conference")
    division: Optional[str] = Field(default=None, description="Division name")

class TeamStats(BaseModel):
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
    season: str = Field(description="NBA season (e.g., '2023-24')")
    scrape_timestamp: datetime = Field(default_factory=datetime.utcnow)
    standings: List[TeamStandings] = Field(default_factory=list, description="Team standings")
    team_stats: List[TeamStats] = Field(default_factory=list, description="Team per-game stats")
    player_stats_by_team: Dict[str, List[PlayerStats]] = Field(default_factory=dict, description="Player stats grouped by team")
    games: List[MatchOdds] = Field(default_factory=list, description="Individual game data")

# ============================================
# GLOBAL CONFIGURATION
# ============================================

DEBUG_MODE = True
OUTPUT_DIR = Path("nba_historical_data")
OUTPUT_DIR.mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('nba_missing_data_scraper.log', encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# ============================================
# UTILITY FUNCTIONS
# ============================================

def random_delay(min_sec: float = 1.0, max_sec: float = 3.0) -> None:
    delay = random.uniform(min_sec, max_sec)
    logger.debug(f"Waiting {delay:.2f} seconds...")
    time.sleep(delay)

def setup_driver():
    logger.info("Setting up Chrome driver...")

    from selenium.webdriver.chrome.service import Service
    from webdriver_manager.chrome import ChromeDriverManager

    options = webdriver.ChromeOptions()
    options.add_argument('--disable-blink-features=AutomationControlled')
    options.add_argument('--disable-dev-shm-usage')
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-gpu')
    options.add_argument('--disable-web-security')
    options.add_argument('--disable-features=VizDisplayCompositor')

    options.add_argument('user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')
    options.add_argument('--window-size=1920,1080')

    if not DEBUG_MODE:
        options.add_argument("--headless")
        logger.info("Running in headless mode")
    else:
        logger.info("Running in DEBUG mode (browser visible)")

    prefs = {
        "credentials_enable_service": False,
        "profile.password_manager_enabled": False,
        "profile.default_content_setting_values.notifications": 2
    }
    options.add_experimental_option("prefs", prefs)

    try:
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=options)

        time.sleep(3)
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
    soup = BeautifulSoup(html_source, 'html.parser')
    comment = soup.find(string=lambda text: isinstance(text, Comment) and f'id="{table_id}"' in text)
    if not comment:
        raise ValueError(f"Could not find commented table with ID: {table_id}")
    df_list = pd.read_html(comment)
    if not df_list:
        raise ValueError(f"Pandas could not parse table from comment: {table_id}")
    return df_list[0]

def get_page_source_and_wait(driver, url, wait_for_id=None, timeout=30):
    logger.info(f"Navigating to: {url}")
    driver.get(url)

    if wait_for_id:
        try:
            WebDriverWait(driver, timeout).until(
                EC.presence_of_element_located((By.ID, wait_for_id))
            )
        except TimeoutException:
            logger.warning(f"Timeout waiting for element {wait_for_id}")
            # Continue anyway

    random_delay(3, 7)
    return driver.page_source

# ============================================
# SCRAPING FUNCTIONS
# ============================================

def scrape_nba_standings(driver, season: str) -> List[TeamStandings]:
    logger.info(f"Scraping NBA standings for season {season}...")

    try:
        year = season.split('-')[0]
        url = f"https://www.basketball-reference.com/leagues/NBA_{year}_standings.html"
        html_source = get_page_source_and_wait(driver, url, wait_for_id="content")

        soup = BeautifulSoup(html_source, 'html.parser')
        all_standings = []

        tables = soup.find_all('table')
        logger.info(f"Found {len(tables)} tables on standings page")

        for table in tables:
            try:
                df = pd.read_html(str(table))[0]

                if 'W' in df.columns and 'L' in df.columns:
                    logger.info(f"Processing standings table with {len(df)} rows")

                    for idx, row in df.iterrows():
                        try:
                            team_col = None
                            for col in df.columns:
                                if 'team' in str(col).lower() or idx == 0:
                                    team_col = col
                                    break

                            if team_col is None:
                                team_col = df.columns[0]

                            team_name_raw = str(row[team_col]).strip()

                            if not team_name_raw or team_name_raw.lower() in ['nan', 'team', 'eastern conference', 'western conference']:
                                continue

                            team_name = team_name_raw.replace('*', '').replace('†', '').strip()

                            wins = losses = win_pct = None

                            wins_col = None
                            for col in df.columns:
                                if str(col).strip() == 'W' or 'wins' in str(col).lower():
                                    wins_col = col
                                    break

                            losses_col = None
                            for col in df.columns:
                                if str(col).strip() == 'L' or 'losses' in str(col).lower():
                                    losses_col = col
                                    break

                            if wins_col and pd.notna(row[wins_col]):
                                try:
                                    wins = int(float(str(row[wins_col]).replace(',', '')))
                                except:
                                    pass

                            if losses_col and pd.notna(row[losses_col]):
                                try:
                                    losses = int(float(str(row[losses_col]).replace(',', '')))
                                except:
                                    pass

                            win_pct_col = None
                            for col in df.columns:
                                if 'w/l%' in str(col).lower() or 'win%' in str(col).lower():
                                    win_pct_col = col
                                    break

                            if win_pct_col and pd.notna(row[win_pct_col]):
                                try:
                                    win_pct = float(row[win_pct_col])
                                except:
                                    pass

                            if win_pct is None and wins is not None and losses is not None and (wins + losses) > 0:
                                win_pct = round(wins / (wins + losses), 3)

                            if wins is not None and losses is not None and win_pct is not None and team_name:
                                table_id = table.get('id', 'no-id')
                                conference = "Eastern" if 'east' in table_id.lower() else "Western"

                                standings = TeamStandings(
                                    team_name=team_name,
                                    wins=wins,
                                    losses=losses,
                                    win_loss_percentage=win_pct,
                                    conference=conference
                                )
                                all_standings.append(standings)
                                logger.info(f"  Added {team_name}: {wins}-{losses} ({win_pct:.3f})")

                        except Exception as e:
                            logger.debug(f"Failed to parse standings row {idx}: {e}")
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
    logger.info(f"Scraping NBA team stats for season {season}...")

    try:
        year = season.split('-')[0]
        url = f"https://www.basketball-reference.com/leagues/NBA_{year}.html"
        html_source = get_page_source_and_wait(driver, url, wait_for_id="content")

        team_stats = []

        soup = BeautifulSoup(html_source, 'html.parser')

        df = None
        try:
            df = parse_commented_table(html_source, table_id="per_game-team")
            logger.info("Found team stats in commented table")
        except Exception as e:
            logger.warning(f"Comment parsing failed: {e}")

            tables = soup.find_all('table')
            logger.info(f"Looking through {len(tables)} regular tables")

            for i, table in enumerate(tables):
                try:
                    table_id = table.get('id', 'no-id')
                    logger.debug(f"Checking table {i}: id='{table_id}'")

                    temp_df = pd.read_html(str(table))[0]
                    logger.debug(f"Table {i} columns: {list(temp_df.columns)}")

                    has_team = 'Team' in temp_df.columns or any('team' in str(col).lower() for col in temp_df.columns)
                    has_pts = 'PTS' in temp_df.columns or 'Points' in str(temp_df.columns).lower()
                    has_games = 'G' in temp_df.columns or any('game' in str(col).lower() for col in temp_df.columns)

                    if has_team and has_pts and has_games and len(temp_df) >= 25:
                        df = temp_df
                        logger.info(f"Found team stats in regular table {i} (id: {table_id}) with {len(df)} rows")
                        break
                except Exception as table_e:
                    logger.debug(f"Failed to parse table {i}: {table_e}")
                    continue

        if df is not None:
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

def scrape_season_data(driver, season: str, scrape_standings: bool = True, scrape_team_stats: bool = True) -> NBASeasonData:
    logger.info(f"Starting NBA data collection for season {season}")

    standings = []
    team_stats = []

    if scrape_standings:
        standings = scrape_nba_standings(driver, season)
        random_delay(2, 4)

    if scrape_team_stats:
        team_stats = scrape_nba_team_stats(driver, season)

    season_data = NBASeasonData(
        season=season,
        standings=standings,
        team_stats=team_stats,
        player_stats_by_team={},
        games=[]
    )

    logger.info(f"Completed season {season}")
    logger.info(f"   Standings: {len(standings)} teams")
    logger.info(f"   Team Stats: {len(team_stats)} teams")

    return season_data

def save_season_data(season_data: NBASeasonData, output_dir: Path):
    season_dir = output_dir / f"season_{season_data.season.replace('-', '_')}"
    season_dir.mkdir(exist_ok=True)

    filename = season_dir / f"nba_season_{season_data.season.replace('-', '_')}_{season_data.scrape_timestamp.strftime('%Y%m%d_%H%M%S')}.json"

    data_dict = season_data.model_dump()

    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(data_dict, f, indent=2, default=str)

    logger.info(f"Saved season data to: {filename}")
    return filename

# ============================================
# MAIN EXECUTION
# ============================================

def main():
    logger.info("="*60)
    logger.info("NBA MISSING DATA FIXER")
    logger.info("Fixing seasons with incomplete data")
    logger.info("="*60)

    driver = None
    try:
        driver = setup_driver()

        # Seasons that need fixing
        missing_data = {
            "2023-24": {"standings": False, "team_stats": True},  # Has standings, needs team stats
            "2025-26": {"standings": True, "team_stats": False}   # Has team stats, needs standings
        }

        for season, needs in missing_data.items():
            logger.info(f"\n{'='*50}")
            logger.info(f"SEASON: {season}")
            logger.info(f"Needs standings: {needs['standings']}")
            logger.info(f"Needs team stats: {needs['team_stats']}")
            logger.info(f"{'='*50}")

            try:
                season_data = scrape_season_data(
                    driver,
                    season,
                    scrape_standings=needs['standings'],
                    scrape_team_stats=needs['team_stats']
                )

                filename = save_season_data(season_data, OUTPUT_DIR)

                logger.info(f"SUCCESS: Fixed season {season}")
                logger.info(f"   File: {filename}")

            except Exception as e:
                logger.error(f"FAILED: Could not fix season {season}: {e}")
                continue

            # Delay between seasons
            random_delay(3, 8)

        logger.info(f"\n{'='*60}")
        logger.info("MISSING DATA FIX COMPLETED!")
        logger.info(f"{'='*60}")

    except KeyboardInterrupt:
        logger.info("\nScraping interrupted by user")

    except Exception as e:
        logger.error(f"Fatal error during scraping: {e}", exc_info=True)

    finally:
        if driver:
            logger.info("Closing browser...")
            driver.quit()
            logger.info("Browser closed successfully")

if __name__ == "__main__":
    main()
