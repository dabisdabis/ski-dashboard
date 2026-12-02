# ⛷️ SuperSkiCard Dashboard (`ski.dabis-ai.com`)

Přehled lyžařských regionů alpské sezónky **SuperSkiCard** s dojezdovou vzdáleností a časem z Prahy 9 (Domanovická 2479), velikostí areálů podle barev (km + počet tratí), aktuálním stavem sněhu a otevřených km/lanovek a odkazy na interaktivní mapu sjezdovek, oficiální web, `snow.cz` a `superskicard.com`.

- **Web:** https://ski.dabis-ai.com (záloha: https://dabisdabis.github.io/ski-dashboard/)
- **Automatická aktualizace:** GitHub Action `.github/workflows/update.yml` stahuje 1× denně v 10:00 SEČ aktuální stav sněhu a otevřených sjezdovek/lanovek ze `snow.cz` a `superskicard.com` a přegeneruje `index.html` (lze spustit i ručně v záložce *Actions → Update Snow & Resort Status → Run workflow*).
