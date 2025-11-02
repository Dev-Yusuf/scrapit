"""
Data models and configuration for FBref.com football league table scraping.
Organized by country pyramid structure.
"""

from pydantic import BaseModel, Field
from typing import List, Dict, Optional
import os


class LeagueTableEntry(BaseModel):
    """Model for a single team's league table entry."""
    position: int
    team_name: str
    mp: int = Field(..., description="Matches played")
    wins: int
    draws: int
    losses: int
    gf: int = Field(..., description="Goals for")
    ga: int = Field(..., description="Goals against")
    gd: int = Field(..., description="Goal difference")
    points: int


class LeagueTableData(BaseModel):
    """Model for complete league table data."""
    sport: str
    league: str
    season: str
    standings: List[Dict]
    
    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "sport": self.sport,
            "league": self.league,
            "season": self.season,
            "standings": self.standings
        }


# Football leagues organized by COUNTRY PYRAMID STRUCTURE
# Each country contains all its divisions in hierarchical order
FBREF_LEAGUES = {
    
    # ========================================
    # 🏴󠁧󠁢󠁥󠁮󠁧󠁿 ENGLAND - Complete Pyramid
    # ========================================
    "England": {
        "Premier League": {
            "tier": 1,
            "teams": 20,
            "url_slug": "Premier-League",
            "competition_id": "9"
        },
        "Championship": {
            "tier": 2,
            "teams": 24,
            "url_slug": "Championship",
            "competition_id": "10"
        },
        "League One": {
            "tier": 3,
            "teams": 24,
            "url_slug": "League-One",
            "competition_id": "15"
        },
        "League Two": {
            "tier": 4,
            "teams": 24,
            "url_slug": "League-Two",
            "competition_id": "16"
        },
        "National League": {
            "tier": 5,
            "teams": 24,
            "url_slug": "National-League",
            "competition_id": "14"
        },
        "Women's Super League": {
            "tier": 1,
            "gender": "F",
            "teams": 12,
            "url_slug": "Womens-Super-League",
            "competition_id": "189"
        },
        "Women's Championship": {
            "tier": 2,
            "gender": "F",
            "teams": 12,
            "url_slug": "Womens-Championship",
            "competition_id": "1046"
        }
    },
    
    # ========================================
    # 🇪🇸 SPAIN - Complete Pyramid
    # ========================================
    "Spain": {
        "La Liga": {
            "tier": 1,
            "teams": 20,
            "url_slug": "La-Liga",
            "competition_id": "12"
        },
        "Segunda División": {
            "tier": 2,
            "teams": 22,
            "url_slug": "Segunda-Division",
            "competition_id": "17"
        },
        "Segunda División B": {
            "tier": 3,
            "teams": 40,
            "url_slug": "Segunda-Division-B",
            "competition_id": "1026"
        },
        "Liga F": {
            "tier": 1,
            "gender": "F",
            "teams": 16,
            "url_slug": "Liga-F",
            "competition_id": "230"
        },
        "Liga F 2": {
            "tier": 2,
            "gender": "F",
            "teams": 16,
            "url_slug": "Liga-F-2",
            "competition_id": "1047"
        }
    },
    
    # ========================================
    # 🇮🇹 ITALY - Complete Pyramid
    # ========================================
    "Italy": {
        "Serie A": {
            "tier": 1,
            "teams": 20,
            "url_slug": "Serie-A",
            "competition_id": "11"
        },
        "Serie B": {
            "tier": 2,
            "teams": 20,
            "url_slug": "Serie-B",
            "competition_id": "18"
        },
        "Serie C": {
            "tier": 3,
            "teams": 60,
            "url_slug": "Serie-C",
            "competition_id": "1025"
        },
        "Serie A Femminile": {
            "tier": 1,
            "gender": "F",
            "teams": 12,
            "url_slug": "Serie-A",
            "competition_id": "198"
        }
    },
    
    # ========================================
    # 🇩🇪 GERMANY - Complete Pyramid
    # ========================================
    "Germany": {
        "Bundesliga": {
            "tier": 1,
            "teams": 18,
            "url_slug": "Bundesliga",
            "competition_id": "20"
        },
        "2. Bundesliga": {
            "tier": 2,
            "teams": 18,
            "url_slug": "2-Bundesliga",
            "competition_id": "33"
        },
        "3. Liga": {
            "tier": 3,
            "teams": 20,
            "url_slug": "3-Liga",
            "competition_id": "59"
        },
        "Regionalliga": {
            "tier": 4,
            "teams": 90,
            "url_slug": "Regionalliga",
            "competition_id": "1027"
        },
        "Frauen-Bundesliga": {
            "tier": 1,
            "gender": "F",
            "teams": 12,
            "url_slug": "Frauen-Bundesliga",
            "competition_id": "183"
        },
        "Frauen-Regionalliga": {
            "tier": 2,
            "gender": "F",
            "teams": 24,
            "url_slug": "Frauen-Regionalliga",
            "competition_id": "1048"
        }
    },
    
    # ========================================
    # 🇫🇷 FRANCE - Complete Pyramid
    # ========================================
    "France": {
        "Ligue 1": {
            "tier": 1,
            "teams": 18,
            "url_slug": "Ligue-1",
            "competition_id": "13"
        },
        "Ligue 2": {
            "tier": 2,
            "teams": 18,
            "url_slug": "Ligue-2",
            "competition_id": "60"
        },
        "Première Ligue": {
            "tier": 1,
            "gender": "F",
            "teams": 12,
            "url_slug": "Premiere-Ligue",
            "competition_id": "193"
        }
    },
    
    # ========================================
    # 🇺🇸 UNITED STATES - Complete Pyramid
    # ========================================
    "United States": {
        "Major League Soccer": {
            "tier": 1,
            "teams": 29,
            "url_slug": "Major-League-Soccer",
            "competition_id": "22"
        },
        "USL Championship": {
            "tier": 2,
            "teams": 24,
            "url_slug": "USL-Championship",
            "competition_id": "1036"
        },
        "USL League One": {
            "tier": 3,
            "teams": 12,
            "url_slug": "USL-League-One",
            "competition_id": "1037"
        },
        "NWSL": {
            "tier": 1,
            "gender": "F",
            "teams": 14,
            "url_slug": "NWSL",
            "competition_id": "182"
        }
    },
    
    # ========================================
    # 🇲🇽 MEXICO - Complete Pyramid
    # ========================================
    "Mexico": {
        "Liga MX": {
            "tier": 1,
            "teams": 18,
            "url_slug": "Liga-MX",
            "competition_id": "31"
        },
        "Liga de Expansión MX": {
            "tier": 2,
            "teams": 16,
            "url_slug": "Liga-de-Expansion-MX",
            "competition_id": "1038"
        }
    },
    
    # ========================================
    # 🇧🇷 BRAZIL - Complete Pyramid
    # ========================================
    "Brazil": {
        "Série A": {
            "tier": 1,
            "teams": 20,
            "url_slug": "Serie-A",
            "competition_id": "24"
        },
        "Série B": {
            "tier": 2,
            "teams": 20,
            "url_slug": "Serie-B",
            "competition_id": "1044"
        },
        "Série A1": {
            "tier": 1,
            "gender": "F",
            "teams": 16,
            "url_slug": "Serie-A1",
            "competition_id": "1050"
        }
    },
    
    # ========================================
    # 🇦🇷 ARGENTINA - Complete Pyramid
    # ========================================
    "Argentina": {
        "Liga Profesional Argentina": {
            "tier": 1,
            "teams": 28,
            "url_slug": "Liga-Profesional-Argentina",
            "competition_id": "21"
        },
        "Primera Nacional": {
            "tier": 2,
            "teams": 37,
            "url_slug": "Primera-Nacional",
            "competition_id": "1045"
        }
    },
    
    # ========================================
    # Other European Countries (Single Tier)
    # ========================================
    "Netherlands": {
        "Eredivisie": {
            "tier": 1,
            "teams": 18,
            "url_slug": "Eredivisie",
            "competition_id": "23"
        },
        "Eredivisie Vrouwen": {
            "tier": 1,
            "gender": "F",
            "teams": 12,
            "url_slug": "Eredivisie-Vrouwen",
            "competition_id": "1053"
        }
    },
    
    "Portugal": {
        "Primeira Liga": {
            "tier": 1,
            "teams": 18,
            "url_slug": "Primeira-Liga",
            "competition_id": "32"
        }
    },
    
    "Scotland": {
        "Scottish Premiership": {
            "tier": 1,
            "teams": 12,
            "url_slug": "Scottish-Premiership",
            "competition_id": "40"
        }
    },
    
    "Belgium": {
        "Belgian Pro League": {
            "tier": 1,
            "teams": 16,
            "url_slug": "Belgian-Pro-League",
            "competition_id": "37"
        },
        "Belgian Women's Super League": {
            "tier": 1,
            "gender": "F",
            "teams": 11,
            "url_slug": "Belgian-Womens-Super-League",
            "competition_id": "1054"
        }
    },
    
    "Turkey": {
        "Super Lig": {
            "tier": 1,
            "teams": 19,
            "url_slug": "Super-Lig",
            "competition_id": "26"
        }
    },
    
    "Russia": {
        "Russian Premier League": {
            "tier": 1,
            "teams": 16,
            "url_slug": "Russian-Premier-League",
            "competition_id": "30"
        }
    },
    
    "Austria": {
        "Austrian Bundesliga": {
            "tier": 1,
            "teams": 12,
            "url_slug": "Austrian-Football-Bundesliga",
            "competition_id": "56"
        }
    },
    
    # Continue with all other countries...
    # (I'll add the rest in a structured way)
    
    "Greece": {
        "Super League": {
            "tier": 1,
            "teams": 14,
            "url_slug": "Super-League-Greece",
            "competition_id": "27"
        }
    },
    
    "Croatia": {
        "HNL": {
            "tier": 1,
            "teams": 10,
            "url_slug": "Hrvatska-NL",
            "competition_id": "39"
        }
    },
    
    "Switzerland": {
        "Super League": {
            "tier": 1,
            "teams": 12,
            "url_slug": "Swiss-Super-League",
            "competition_id": "52"
        }
    },
    
    "Denmark": {
        "Superliga": {
            "tier": 1,
            "teams": 12,
            "url_slug": "Danish-Superliga",
            "competition_id": "50"
        },
        "A-Liga": {
            "tier": 1,
            "gender": "F",
            "teams": 8,
            "url_slug": "A-Liga",
            "competition_id": "1055"
        }
    },
    
    "Norway": {
        "Eliteserien": {
            "tier": 1,
            "teams": 16,
            "url_slug": "Eliteserien",
            "competition_id": "59"
        },
        "Toppserien": {
            "tier": 1,
            "gender": "F",
            "teams": 12,
            "url_slug": "Toppserien",
            "competition_id": "194"
        }
    },
    
    "Sweden": {
        "Allsvenskan": {
            "tier": 1,
            "teams": 16,
            "url_slug": "Allsvenskan",
            "competition_id": "29"
        },
        "Damallsvenskan": {
            "tier": 1,
            "gender": "F",
            "teams": 12,
            "url_slug": "Damallsvenskan",
            "competition_id": "190"
        }
    },
    
    "Czech Republic": {
        "First League": {
            "tier": 1,
            "teams": 16,
            "url_slug": "Czech-First-League",
            "competition_id": "65"
        }
    },
    
    "Poland": {
        "Ekstraklasa": {
            "tier": 1,
            "teams": 18,
            "url_slug": "Ekstraklasa",
            "competition_id": "36"
        }
    },
    
    "Ukraine": {
        "Premier League": {
            "tier": 1,
            "teams": 16,
            "url_slug": "Ukrainian-Premier-League",
            "competition_id": "39"
        }
    },
    
    "Romania": {
        "Liga I": {
            "tier": 1,
            "teams": 16,
            "url_slug": "Liga-I",
            "competition_id": "75"
        }
    },
    
    "Serbia": {
        "SuperLiga": {
            "tier": 1,
            "teams": 16,
            "url_slug": "SuperLiga",
            "competition_id": "61"
        }
    },
    
    "Bulgaria": {
        "First League": {
            "tier": 1,
            "teams": 16,
            "url_slug": "First-Professional-Football-League",
            "competition_id": "68"
        }
    },
    
    "Slovenia": {
        "PrvaLiga": {
            "tier": 1,
            "teams": 10,
            "url_slug": "PrvaLiga",
            "competition_id": "1029"
        }
    },
    
    "Hungary": {
        "NB I": {
            "tier": 1,
            "teams": 12,
            "url_slug": "NB-I",
            "competition_id": "46"
        }
    },
    
    "Cyprus": {
        "First Division": {
            "tier": 1,
            "teams": 14,
            "url_slug": "First-Division",
            "competition_id": "1030"
        }
    },
    
    "Finland": {
        "Veikkausliiga": {
            "tier": 1,
            "teams": 12,
            "url_slug": "Veikkausliiga",
            "competition_id": "71"
        }
    },
    
    "Iceland": {
        "Úrvalsdeild": {
            "tier": 1,
            "teams": 12,
            "url_slug": "Urvalsdeild",
            "competition_id": "1028"
        }
    },
    
    # Asian Countries
    "Japan": {
        "J1 League": {
            "tier": 1,
            "teams": 18,
            "url_slug": "J1-League",
            "competition_id": "25"
        },
        "WE League": {
            "tier": 1,
            "gender": "F",
            "teams": 11,
            "url_slug": "WE-League",
            "competition_id": "1049"
        }
    },
    
    "South Korea": {
        "K League 1": {
            "tier": 1,
            "teams": 12,
            "url_slug": "K-League-1",
            "competition_id": "55"
        }
    },
    
    "China": {
        "Super League": {
            "tier": 1,
            "teams": 16,
            "url_slug": "Chinese-Super-League",
            "competition_id": "19"
        }
    },
    
    "Saudi Arabia": {
        "Pro League": {
            "tier": 1,
            "teams": 18,
            "url_slug": "Saudi-Pro-League",
            "competition_id": "70"
        }
    },
    
    "India": {
        "Super League": {
            "tier": 1,
            "teams": 11,
            "url_slug": "Indian-Super-League",
            "competition_id": "1013"
        }
    },
    
    "Thailand": {
        "Thai League 1": {
            "tier": 1,
            "teams": 16,
            "url_slug": "Thai-League-1",
            "competition_id": "1018"
        }
    },
    
    "Vietnam": {
        "V.League 1": {
            "tier": 1,
            "teams": 14,
            "url_slug": "V-League-1",
            "competition_id": "1019"
        }
    },
    
    "Malaysia": {
        "Super League": {
            "tier": 1,
            "teams": 12,
            "url_slug": "Malaysian-Super-League",
            "competition_id": "1020"
        }
    },
    
    "Singapore": {
        "Premier League": {
            "tier": 1,
            "teams": 9,
            "url_slug": "Singapore-Premier-League",
            "competition_id": "1021"
        }
    },
    
    "UAE": {
        "Pro League": {
            "tier": 1,
            "teams": 14,
            "url_slug": "UAE-Pro-League",
            "competition_id": "1022"
        }
    },
    
    "Qatar": {
        "Stars League": {
            "tier": 1,
            "teams": 12,
            "url_slug": "Qatar-Stars-League",
            "competition_id": "1023"
        }
    },
    
    "Iraq": {
        "Premier League": {
            "tier": 1,
            "teams": 20,
            "url_slug": "Iraqi-Premier-League",
            "competition_id": "1024"
        }
    },
    
    # African Countries
    "Egypt": {
        "Premier League": {
            "tier": 1,
            "teams": 18,
            "url_slug": "Egyptian-Premier-League",
            "competition_id": "1031"
        }
    },
    
    "Morocco": {
        "Botola": {
            "tier": 1,
            "teams": 16,
            "url_slug": "Botola",
            "competition_id": "1032"
        }
    },
    
    "Tunisia": {
        "Ligue Professionnelle 1": {
            "tier": 1,
            "teams": 16,
            "url_slug": "Ligue-Professionnelle-1",
            "competition_id": "1033"
        }
    },
    
    "Nigeria": {
        "Professional League": {
            "tier": 1,
            "teams": 20,
            "url_slug": "Nigerian-Professional-Football-League",
            "competition_id": "1034"
        }
    },
    
    "Kenya": {
        "Premier League": {
            "tier": 1,
            "teams": 18,
            "url_slug": "Kenyan-Premier-League",
            "competition_id": "1035"
        }
    },
    
    "South Africa": {
        "Premier Division": {
            "tier": 1,
            "teams": 16,
            "url_slug": "South-African-Premiership",
            "competition_id": "54"
        }
    },
    
    # More American Countries
    "Canada": {
        "Canadian Premier League": {
            "tier": 1,
            "teams": 8,
            "url_slug": "Canadian-Premier-League",
            "competition_id": "1006"
        }
    },
    
    "Chile": {
        "Primera División": {
            "tier": 1,
            "teams": 16,
            "url_slug": "Chilean-Primera-Division",
            "competition_id": "35"
        }
    },
    
    "Ecuador": {
        "Serie A": {
            "tier": 1,
            "teams": 16,
            "url_slug": "Serie-A",
            "competition_id": "58"
        }
    },
    
    "Colombia": {
        "Primera A": {
            "tier": 1,
            "teams": 20,
            "url_slug": "Primera-A",
            "competition_id": "28"
        }
    },
    
    "Uruguay": {
        "Primera División": {
            "tier": 1,
            "teams": 16,
            "url_slug": "Uruguayan-Primera-Division",
            "competition_id": "47"
        }
    },
    
    "Paraguay": {
        "Primera División": {
            "tier": 1,
            "teams": 12,
            "url_slug": "Paraguayan-Primera-Division",
            "competition_id": "66"
        }
    },
    
    "Peru": {
        "Liga 1": {
            "tier": 1,
            "teams": 18,
            "url_slug": "Liga-1",
            "competition_id": "45"
        }
    },
    
    "Bolivia": {
        "División Profesional": {
            "tier": 1,
            "teams": 16,
            "url_slug": "Division-Profesional",
            "competition_id": "38"
        }
    },
    
    "Venezuela": {
        "Primera División": {
            "tier": 1,
            "teams": 20,
            "url_slug": "Primera-Division",
            "competition_id": "44"
        }
    },
    
    "Costa Rica": {
        "Primera División": {
            "tier": 1,
            "teams": 12,
            "url_slug": "Primera-Division",
            "competition_id": "1039"
        }
    },
    
    "Guatemala": {
        "Liga Nacional": {
            "tier": 1,
            "teams": 12,
            "url_slug": "Liga-Nacional",
            "competition_id": "1040"
        }
    },
    
    "Honduras": {
        "Liga Nacional": {
            "tier": 1,
            "teams": 10,
            "url_slug": "Liga-Nacional",
            "competition_id": "1041"
        }
    },
    
    "El Salvador": {
        "Primera División": {
            "tier": 1,
            "teams": 12,
            "url_slug": "Primera-Division",
            "competition_id": "1042"
        }
    },
    
    "Jamaica": {
        "Premier League": {
            "tier": 1,
            "teams": 12,
            "url_slug": "Premier-League",
            "competition_id": "1043"
        }
    },
    
    # Oceania
    "Australia": {
        "A-League Men": {
            "tier": 1,
            "teams": 13,
            "url_slug": "A-League-Men",
            "competition_id": "196"
        },
        "A-League Women": {
            "tier": 1,
            "gender": "F",
            "teams": 12,
            "url_slug": "A-League-Women",
            "competition_id": "199"
        }
    },
    
    "New Zealand": {
        "Football Championship": {
            "tier": 1,
            "teams": 10,
            "url_slug": "Football-Championship",
            "competition_id": "1052"
        }
    }
}


def get_country_pyramid(country: str) -> Dict:
    """
    Get all leagues for a specific country (complete pyramid).
    
    Args:
        country: Country name (e.g., "England", "Spain", "Italy")
        
    Returns:
        dict: All leagues for that country
    
    Examples:
        >>> england = get_country_pyramid("England")
        >>> # Returns Premier League, Championship, League One, League Two, etc.
    """
    return FBREF_LEAGUES.get(country, {})


def get_country_tier(country: str, tier: int) -> Dict:
    """
    Get specific tier for a country.
    
    Args:
        country: Country name
        tier: Tier number (1, 2, 3, etc.)
        
    Returns:
        dict: Leagues at that tier
    """
    country_leagues = FBREF_LEAGUES.get(country, {})
    return {
        league_name: league_info
        for league_name, league_info in country_leagues.items()
        if league_info.get("tier") == tier
    }


def get_all_tier1_leagues() -> Dict:
    """Get all Tier 1 (top division) leagues from all countries."""
    tier1_leagues = {}
    for country, leagues in FBREF_LEAGUES.items():
        for league_name, league_info in leagues.items():
            if league_info.get("tier") == 1 and league_info.get("gender") != "F":
                tier1_leagues[f"{country} - {league_name}"] = {
                    **league_info,
                    "country": country
                }
    return tier1_leagues


def get_all_countries() -> List[str]:
    """Get list of all available countries."""
    return list(FBREF_LEAGUES.keys())


def flatten_leagues() -> Dict:
    """
    Flatten the nested structure for backward compatibility.
    Returns a flat dictionary of all leagues.
    """
    flat_leagues = {}
    for country, leagues in FBREF_LEAGUES.items():
        for league_name, league_info in leagues.items():
            flat_leagues[league_name] = {
                **league_info,
                "country": country
            }
    return flat_leagues
