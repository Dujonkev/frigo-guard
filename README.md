<p align="center"><img src="custom_components/frigo_guard/brand/logo@2x.png" alt="Frigo Guard" width="320"></p>

<h1 align="center">🧊 Frigo Guard pour Home Assistant</h1>

<p align="center"><b>Sois prévenu quand ton frigo ou ton congélateur se réchauffe, avant de perdre ce qu'il y a dedans.</b></p>

<p align="center">
  <a href="https://github.com/Dujonkev/frigo-guard/releases"><img src="https://img.shields.io/github/v/release/Dujonkev/frigo-guard?label=version&color=0b5fa5" alt="Dernière version"></a>
  <a href="https://github.com/Dujonkev/frigo-guard/actions/workflows/validate.yaml"><img src="https://github.com/Dujonkev/frigo-guard/actions/workflows/validate.yaml/badge.svg" alt="Validation"></a>
  <a href="https://forum.hacf.fr/t/86967"><img src="https://img.shields.io/badge/forum-HACF-18BCF2" alt="Sujet sur le forum HACF"></a>
  <a href="https://buymeacoffee.com/mrdjango"><img src="https://img.shields.io/badge/M'offrir%20un%20caf%C3%A9-FF813F?logo=buymeacoffee&logoColor=white" alt="M'offrir un café"></a>
</p>

<p align="center"><i>English summary at the <a href="#-english">end of this page</a>.</i></p>

Une alerte « température supérieure à 8 °C » sonne chaque fois qu'on range les courses, et ne dit rien si la pile du capteur est morte. Frigo Guard suit **la durée** du réchauffement, sa **vitesse**, et vérifie que le capteur parle encore.

Marche avec **n'importe quel capteur de température** déjà présent dans Home Assistant (Zigbee, Bluetooth, Wi-Fi…). 100 % local.

## 🚀 Installation

1. **Paramètres → Marketplace → Ajouter grâce à un lien** → colle `https://github.com/Dujonkev/frigo-guard` → **Ajouter**.
2. Installe **Frigo Guard**, puis redémarre Home Assistant.
3. **Paramètres → Appareils et services → Ajouter une intégration → Frigo Guard**.

Ajoute-la une fois par appareil. Prérequis : Home Assistant **2025.2** ou plus récent. Installation manuelle possible : copie `custom_components/frigo_guard` dans `/config/custom_components/`.

## 🌡️ Les états

| État | Quand (réglages d'origine d'un frigo) |
| --- | --- |
| **OK** | 5 °C ou moins, ou réchauffement de moins de 20 min (porte ouverte, courses) |
| **À surveiller** | Au-dessus de 5 °C depuis 20 min |
| **Trop chaud** | 8 °C ou plus depuis 20 min |
| **Critique** | 8 °C ou plus depuis 2 h |
| **Pas de mesure** | Capteur indisponible, ou muet depuis 3 h |
| **En pause** | Tu as allumé « Pause » : seules les alertes critiques passent |

Pour un congélateur, les seuils proposés sont -15 °C et -12 °C. Tout se règle avec **Configurer**.

## 🧩 Entités

| Entité | Rôle |
| --- | --- |
| `sensor` **État** | L'état ci-dessus, avec la température et les heures de début en attributs |
| `sensor` **Tendance** | Vitesse de réchauffement ou de refroidissement (°C/h), sur les 90 dernières minutes |
| `sensor` **Temps au-dessus du seuil** | Minutes depuis le début du réchauffement |
| `sensor` **Température maximale atteinte** | Pic du réchauffement en cours |
| `binary_sensor` **Trop chaud** | Allumé en « Trop chaud » et « Critique » |
| `binary_sensor` **Capteur muet** | Allumé quand le capteur ne donne plus rien |
| `sensor` **Temps avant trop chaud** | Estimation, si le réchauffement continue pareil |
| `sensor` **Température moyenne sur 24 h** | Avec minimum et maximum en attributs |
| `sensor` **Réglage du thermostat** | Trop froid, bon réglage ou pas assez froid, après 12 h de mesures |
| `sensor` **Dernier réchauffement** | Fin du dernier épisode « trop chaud », avec sa durée et son pic |
| `sensor` **Humidité** et `binary_sensor` **Humidité haute** | Si l'appareil du capteur donne l'humidité ; alerte au-dessus de 85 % pendant une heure |
| `sensor` **Pile du capteur** et `binary_sensor` **Pile faible** | Si l'appareil du capteur donne sa pile |
| `binary_sensor` **Risque de gel** | Frigo resté à 0 °C ou moins pendant 20 min |
| `switch` **Pause** | Fait taire les alertes pendant une heure, puis s'éteint tout seul |
| `binary_sensor` **Porte oubliée**, `sensor` **Ouvertures aujourd'hui** et **Pile du capteur de porte** | Avec un capteur de porte |
| `sensor` **Puissance** | Puissance instantanée en W (si un capteur de puissance est choisi) |
| `sensor` **Consommation du jour** et `binary_sensor` **Consommation du jour faible** | Énergie journalière en kWh (remise à zéro à minuit) et alerte si elle reste sous le seuil à partir de l'heure choisie (20 h par défaut) |

L'humidité et la pile sont trouvées toutes seules quand elles viennent du même appareil que la température. Sinon, choisis-les dans **Configurer**.

## 🔔 Être prévenu

Importe le blueprint [`alerte_frigo.yaml`](blueprints/automation/frigo_guard/alerte_frigo.yaml) (**Paramètres → Automatisations → Blueprints → Importer**), choisis le capteur **État**, puis l'action :

```yaml
action: notify.notify
data:
  title: "{{ titre }}"
  message: "{{ message }}"
```

## 📋 Carte fournie

<p align="center"><img src="docs/carte.png" alt="Carte Frigo Guard" width="330"></p>

Elle est chargée automatiquement. Sur ton tableau de bord : **Modifier → Ajouter une carte**, puis cherche « Frigo Guard ». En YAML :

```yaml
type: custom:frigo-guard-card
```

Avec plusieurs appareils, choisis le bon dans l'éditeur de la carte.

## 💡 Bon à savoir

- Le réchauffement en cours est gardé si Home Assistant redémarre.
- Si le capteur se tait puis revient toujours chaud, le temps de silence est compté : mieux vaut une alerte de trop.
- Le capteur mesure l'air, qui se réchauffe plus vite que les aliments. Place-le au milieu, loin de la porte.
- Frigo Guard ne dit **pas** si un aliment est encore bon. En cas de doute, jette-le.

## 🇬🇧 English

Frigo Guard watches a fridge or freezer using any temperature sensor you already have. It tracks how long and how fast the appliance has been warming up, ignores short door openings, and warns you when the sensor itself goes silent. It also shows humidity and sensor battery (found automatically), optional instantaneous power (W) and daily energy (kWh) with a low daily consumption alert, a 24-hour average with a thermostat hint, the time left before it gets too warm, a pause switch for cooking, and comes with its own dashboard card. Fully local, configured from the UI, English and French. It does not tell you whether food is still safe to eat.

## Licence

[MIT](LICENSE)
