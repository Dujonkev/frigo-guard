# Journal des versions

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
