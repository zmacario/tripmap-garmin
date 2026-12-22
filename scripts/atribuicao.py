"""Atribuição das fontes de dados nos arquivos gerados (ODbL do OpenStreetMap e demais fontes)."""
import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I não põe a pasta do script no path
import i18n  # noqa: E402

OSM = "OpenStreetMap contributors"
ODBL = "https://opendatacommons.org/licenses/odbl/1-0/"
FONTES = i18n.t("gpx.attribution")


def atribuir_gpx(gpx, extra=""):
    """Preenche metadata/copyright e a descrição do GPX com a atribuição exigida pela ODbL."""
    gpx.creator = "tripmap-garmin"
    gpx.copyright_author = OSM
    gpx.copyright_year = str(datetime.date.today().year)
    gpx.copyright_license = ODBL
    gpx.description = (FONTES + (" " + extra if extra else "")).strip()
    return gpx
