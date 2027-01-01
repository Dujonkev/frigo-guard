# Journal des versions

## 1.2.1

- **Carte** : icônes de thermomètre fiables pour la tendance (hausse, baisse, stable).
- **Carte** : affichage adapté aux écrans étroits et au mobile.
- **Blueprint** : version minimale de Home Assistant déclarée (`min_version`).

## 1.2.0

- **Puissance instantanée (W) et énergie journalière (kWh)** : capteurs facultatifs (prise connectée) affichés sur la carte `custom:frigo-guard-card` uniquement lorsqu'ils sont configurés.
- **Alerte « Consommation du jour faible »** (`binary_sensor`) : prévient si l'appareil consomme sous un seuil réglable (en kWh, `0` pour désactiver) à partir d'une heure configurable (20 h par défaut, pour éviter les fausses alertes après la remise à zéro de minuit), et maintient l'alerte au passage de minuit tant que la consommation n'est pas revenue à la normale.
- Rien à refaire : tes réglages existants sont gardés.

## 1.1.0

- **Humidité et pile du capteur**, trouvées toutes seules sur le même appareil. La pile peut être en pourcentage, en trois niveaux (faible, moyenne, bonne) ou une simple alerte. Alertes « Humidité haute » et « Pile faible ».
- **Interrupteur « Pause »** : fait taire les alertes pendant une heure, le temps de cuisiner ou de ranger les courses. L'état critique passe toujours.
- **Moyenne sur 24 h et réglage du thermostat** : trop froid, bon réglage ou pas assez froid.
- **Temps avant trop chaud**, **risque de gel** (frigo) et **dernier réchauffement** (durée et pic).
- **Ouvertures aujourd'hui** et pile du capteur de porte, si tu en as un.
- **Nouvelle carte `custom:frigo-guard-card`**, chargée automatiquement, avec la courbe des dernières 24 heures.
- Rien à refaire : tes réglages de la 1.0 sont gardés.

## 1.0.0

Première version : états du froid selon la durée, tendance, pic, capteur muet, porte oubliée, blueprint d’alerte.
