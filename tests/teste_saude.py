"""Fusão de hospitais OSM + CNES (scripts/saude.py), sem internet."""
import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import saude
a={"lon":-43.0,"lat":-22.0,"nome":"Hospital Municipal Sao Jose","tel":"","fonte":"OSM"}
b={"lon":-43.005,"lat":-22.003,"nome":"Hospital Municipal São José (Hospital)","tel":"(24)1234","cnes":"123","fonte":"CNES"}
c={"lon":-43.005,"lat":-22.003,"nome":"UPA 24h Centro (UPA)","tel":"1","fonte":"CNES"}
assert saude.mesmo_estab(a,b) and not saude.mesmo_estab(a,c)
assert saude.fundir(a,b) and a["tel"]=="(24)1234" and a["cnes"]=="123"
print("saude ok")
