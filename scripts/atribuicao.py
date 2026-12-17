"""Atribuição das fontes de dados nos arquivos gerados (ODbL do OpenStreetMap e demais fontes)."""
import datetime

OSM = "OpenStreetMap contributors"
ODBL = "https://opendatacommons.org/licenses/odbl/1-0/"
FONTES = "Dados: © OpenStreetMap contributors (ODbL 1.0, openstreetmap.org/copyright); saúde: CNES/DataSUS."


def atribuir_gpx(gpx, extra=""):
    """Preenche metadata/copyright e a descrição do GPX com a atribuição exigida pela ODbL."""
    gpx.creator = "tripmap-garmin"
    gpx.copyright_author = OSM
    gpx.copyright_year = str(datetime.date.today().year)
    gpx.copyright_license = ODBL
    gpx.description = (FONTES + (" " + extra if extra else "")).strip()
    return gpx
