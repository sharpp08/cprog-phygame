[1mdiff --git a/README.md b/README.md[m
[1mindex d1f368b..5937592 100644[m
[1m--- a/README.md[m
[1m+++ b/README.md[m
[36m@@ -76,7 +76,20 @@[m [mThe main menu uses a moonlit clearing, layered tree silhouettes, a pond, worn tr[m
 - Melee attacks and throwable grenades.[m
 - Health, damage feedback, and survival resources.[m
 [m
[31m-### Infected and horror systems[m
[32m+[m[32m### Sanity & Psychological Horror System[m
[32m+[m
[32m+[m[32m- **Sanity Bar & Mechanics:** Starts at 100%. Darkness and unlit survival steadily erode sanity (down to 0%), while a working flashlight with battery power slowly steadies and restores sanity. Sanity never exceeds 100% or falls below 0%.[m
[32m+[m[32m- **Mental Condition States & HUD:** Integrated into the survival HUD with animated bar eases and condition color coding:[m
[32m+[m[32m  - **70–100% (Stable):** Normal calm mental condition.[m
[32m+[m[32m  - **40–69% (Unsettled):** Slight purple tint and mind-fracturing warnings.[m
[32m+[m[32m  - **20–39% (Dangerous):** Red warning indication and agitated infected aggression.[m
[32m+[m[32m  - **0–19% (Critical):** Flashing critical warning and BERSERK state for relentless hords.[m
[32m+[m[32m- **Monster Aggression System:** As sanity collapses (`sanity_pressure = 1.0 - sanity / 100.0`), monsters become significantly more dangerous and unpredictable:[m
[32m+[m[32m  - **Medium Sanity:** Faster movement speeds and more persistent pursuit.[m
[32m+[m[32m  - **Low Sanity:** Shorter attack cooldowns, increased damage intensity, and unpredictable weaving/wobbling movement during pursuit.[m
[32m+[m[32m  - **Critical Sanity:** Relentless berserk state with maximum aggression and attack intensity.[m
[32m+[m[32m- **Flashlight Importance:** Essential for psychological survival. Depleted batteries cannot restore sanity, forcing strategic resource management and battery replacements (**B** key).[m
[32m+[m[32m- **Save & Load Integration:** Fully persists sanity across save games with automatic migration and backward compatibility for older save files (defaulting to 100% sanity).[m
 [m
 The game includes multiple infected archetypes with different movement and combat characteristics, including regular infected, Runners, Brutes/Tanks, Crawlers, Exploders, Stalkers, Screamers, and Armored infected.[m
 [m
