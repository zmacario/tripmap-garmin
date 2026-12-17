"""Testes de unidade: filtros de portaria, nomes de pontos sem nome e recorte da trilha."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from shapely.geometry import LineString
import roteiro as R

assert R.e_portaria({"amenity": "ranger_station"})
assert R.e_portaria({"barrier": "gate", "name": "Portaria Bonfim"})
assert not R.e_portaria({"name": "Andorinhas Futebol Clube - Sede", "leisure": "sports_centre"})
assert not R.e_portaria({"name": "Sede da Associação"})
assert R.descricao_tipo({"natural": "spring"}) == "nascente"

# trilha A-B-C-D em duas ways com uma folga de ~10 m entre elas; recorte de B até C
ida, volta = R.projetores(-22.5)
l1 = LineString([(-43.00, -22.50), (-43.01, -22.50), (-43.02, -22.50)])
l2 = LineString([(-43.02009, -22.50), (-43.03, -22.50), (-43.04, -22.50)])
lin, aviso = R.recortar_entre([l1, l2], (-43.01, -22.5001), (-43.03, -22.5001), ida, volta)
assert lin is not None and aviso is None, aviso
xs = [x for x, _ in lin.coords]
assert abs(min(xs) + 43.03) < 1e-6 and abs(max(xs) + 43.01) < 1e-6, xs
lin, aviso = R.recortar_entre([l1, LineString([(-43.5, -22.5), (-43.6, -22.5)])], (-43.0, -22.5), (-43.6, -22.5), ida, volta)
assert lin is None and "ligados" in aviso
print("teste_pontos OK")
# Abrigos do OSM: filtro estrito (só no GPX, como "não verificado")
assert R.e_abrigo({"tourism": "alpine_hut", "name": "Abrigo do Açu"})
assert R.e_abrigo({"amenity": "shelter", "name": "Refúgio do Pico"})
assert not R.e_abrigo({"tourism": "alpine_hut", "name": "Pousada In Garden"})
assert not R.e_abrigo({"tourism": "alpine_hut", "name": "Pousada Abrigo da Serra"})
assert not R.e_abrigo({"amenity": "shelter", "shelter_type": "rock_shelter"})          # sem nome de abrigo
assert not R.e_abrigo({"amenity": "shelter", "shelter_type": "public_transport", "name": "Abrigo de ônibus"})
assert not R.e_abrigo({"amenity": "shelter", "name": "Abrigo Sítio Vista Linda"})
