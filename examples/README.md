# Examples

Copy one to `trips/` and change it. The fields are explained in [The trip file](../docs/trip-file.md).

*Copie um para `trips/` e mude o que precisar. Os campos estão em [O arquivo do roteiro](../docs/pt-BR/trip-file.md).*

| Example | Type | Where |
|---|---|---|
| [out-and-back_laguna-69](out-and-back_laguna-69/trip.yaml) | day hike, out and back, 6.5 km each way | Huascarán National Park, Peru |
| [out-and-back_morro-do-acu](out-and-back_morro-do-acu/trip.yaml) | day hike, out and back, 8 km each way | Serra dos Órgãos National Park, Brazil |
| [traverse_santa-cruz](traverse_santa-cruz/trip.yaml) | traverse of several days, 44 km | Huascarán National Park, Peru |
| [road-trip_quebrada-de-los-cuervos](road-trip_quebrada-de-los-cuervos/trip.yaml) | road trip, 329 km each way | Montevideo to Treinta y Tres, Uruguay |

```
cp -r examples/out-and-back_laguna-69 trips/
bin/tripmap trip trips/out-and-back_laguna-69
```

The points come from OpenStreetMap. These files show how the tool works. They are not a travel guide: check access, rules
and conditions with the park.
