<p align="center"><img src="custom_components/frigo_guard/brand/logo@2x.png" alt="Frigo Guard" width="320"></p>

<h1 align="center">🧊 Frigo Guard pour Home Assistant</h1>

<p align="center"><b>Sois prévenu quand ton frigo ou ton congélateur se réchauffe, avant de perdre ce qu'il y a dedans.</b></p>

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
| `binary_sensor` **Porte oubliée** | Si tu as choisi un capteur de porte |

## 🔔 Être prévenu

Importe le blueprint [`alerte_frigo.yaml`](blueprints/automation/frigo_guard/alerte_frigo.yaml) (**Paramètres → Automatisations → Blueprints → Importer**), choisis le capteur **État**, puis l'action :

```yaml
action: notify.notify
data:
  title: "{{ titre }}"
  message: "{{ message }}"
```

## 📋 Carte prête à l'emploi

```yaml
type: tile
entity: sensor.frigo_etat
name: Frigo
state_content:
  - state
  - temperature
```

## 💡 Bon à savoir

- Le réchauffement en cours est gardé si Home Assistant redémarre.
- Si le capteur se tait puis revient toujours chaud, le temps de silence est compté : mieux vaut une alerte de trop.
- Le capteur mesure l'air, qui se réchauffe plus vite que les aliments. Place-le au milieu, loin de la porte.
- Frigo Guard ne dit **pas** si un aliment est encore bon. En cas de doute, jette-le.

## 🇬🇧 English

Frigo Guard watches a fridge or freezer using any temperature sensor you already have. It tracks how long and how fast the appliance has been warming up, ignores short door openings, and warns you when the sensor itself goes silent. Fully local, configured from the UI, English and French. It does not tell you whether food is still safe to eat.

## Licence

[MIT](LICENSE)
