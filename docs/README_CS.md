## 2.31.3 – Material Presets • Mesh

Vyberte vlastní mesh v Object Mode. V panelu Terrain → Material Presets • Mesh vyberte sadu. Po změně parametrů znovu použijte Apply to Selected Mesh. Výsledek je v modifikátoru TSG • Mesh Materials. Původní sloty zůstávají na objektu. Materiál lze upravit v uzlu Set Material. Nová aplikace sestaví novou kopii.

- Auto Landscape používá místní výšku Z a sklon jednotlivých ploch. Pro přesnější přechody pomůže hustší síť. První zapnutá vrstva Lowlands je souvislým podkladem. Virtuální hladina určuje pás pláže, nevytváří vodní plochu. Cesty, ruční kresba, výchozy a odtok se automaticky negenerují.
- Single Region pokryje objekt první aktivní vrstvou vybrané oblasti. Další vrstvy si ponechají své masky. U starších dvojic A/B je mix zjednodušený.
- Single Material nabídne jednotlivé zdrojové materiály bez regionálních masek.
- Triplanar používá opakovatelné obrázkové textury. Speciální shadery a masky vyžadující původní UV či atributy mohou vypadat odlišně. Vyšší opakování zmenší vzor.

## 2.31.2 – Souvislý podklad Rock

V Custom Material Rock zapněte **Souvislý podklad Rock** a použijte **Apply Materials**. První zapnutá vrstva s materiálem slouží jako podklad bez vlastní masky se silou 100 %. Ostatní vrstvy si ponechají své masky. Vypnutím volby se obnoví původní míchání.

Při začátku 30° a šířce přechodu 10° dosáhne Rock na suchém svahu plné váhy od 40°. Pozdější vrstvy jako cesty a ruční malba mají dál přednost. Volba se ukládá do materiálových presetů. Ve starších sadách je vypnutá.

## 2.31.1 – Vlastní presety materiálů

Tato úprava vychází přímo z verze 2.31.0. Stávající terény z této verze nevyžadují přestavbu Geometry Nodes.

### První použití

1. Vyberte svůj terén a v panelu **Terrain** nastavte materiály jako obvykle. Zkontrolujte výsledek přes **Apply Materials**.
2. Mezi **Heightmap Generator** a **Custom Material Rock** otevřete **Material Presets**. Klikněte na **Uložit jako nový**, zadejte například **Šumava po dešti** a uložte.
3. V novém projektu vytvořte nebo vyberte terén. Otevřete **Material Presets**, v nabídce **Vybrat sadu** zvolte uložený název a klikněte na **Použít preset**. Povrch se sestaví automaticky. Načtení na terén lze vrátit pomocí **Ctrl+Z**.
4. Chcete-li převzít pouze skály, nastavte **Načíst → Rock**. Vypnutím **Včetně hranic oblastí** ponecháte na novém terénu jeho původní hranice sklonu, výšky a přechodů. Masky jednotlivých vrstev a jejich šum se nadále přenesou. Pokud vybraná oblast v presetu žádný materiál nemá, zůstanou původní materiály zachovány.

### Co sada obsahuje

- Rock, Beach, Lowlands, LowGround a Highlands včetně pořadí vrstev, zapnutí, masek, síly mixu, seedu, projekce, měřítka, rotace, bumpu, displacementu a limitu reliéfu. Dočasný náhled masky a Solo se nepřenášejí.
- Rock zahrnuje i suť. Beach zahrnuje dno, Lowlands také Ground a Runoff. Road přenese oba povrchy a jejich mix. Rock Outcrop zahrnuje stěnu, úpatí a vrchol. Water přenese materiál vody.
- **Celá sada** nahradí všechny oblasti včetně prázdných. Zahrnuje společné mapování, Terrain UV Mapping, globální vrstvy, materiál malovaných míst a režim povrchu. Načtení samotné oblasti ponechá společné mapování cílového terénu. U terénu bez vlastních vrstev lze uložit i přímo přiřazený samostatný materiál.
- Materiálové presety nemění tvar terénu, jeho seed, rozlišení, křivky, malovaná data, hladinu vody, nastavení Geo-Scatter ani modifikátor Subdivision. Výsledek masek závisí na skutečném tvaru terénu. Vodu nebo skalní výchoz zapněte v příslušném panelu. U masky vzdálenosti se střed vyhledá podle názvu objektu v cílové scéně. Pokud chybí, vyberte jej znovu.

### Soubory a zálohování

**Uložit jako nový** i **Přepsat** vždy ukládají celou sadu. Volba oblasti platí jen při načítání. Ikona tužky přejmenuje sadu, koš ji po potvrzení přesune do podsložky **Archiv**. Souborové operace jsou nezávislé na Ctrl+Z ve scéně.

Ikona složky otevře uživatelský adresář Blenderu **datafiles/terrain_styles/material_presets**. Každý preset je jeden soubor s příponou **.tsg.blend**. Pro zálohu jej zkopírujte do bezpečného umístění. Při přenosu do jiné verze Blenderu vložte soubory do adresáře otevřeného stejnou ikonou v nové verzi.

Preset obsahuje zdrojové materiály a jejich uzly. Vrstvy zůstanou po načtení upravitelné. Ruční zásahy do výsledného generovaného shaderu mimo ovladače doplňku se při sestavování vrstev mohou ztratit. Před uložením uložte také případné rozpracované úpravy obrázků.

Zabalené obrázky zůstávají uvnitř presetu. Externí soubory včetně velkých textur Quixel zůstávají na disku a preset na ně odkazuje plnou cestou. Chcete-li přenosnou sadu, zabalte potřebné textury v Blenderu před uložením presetu. Po přesunutí externí textury ji vraťte na původní místo nebo vytvořte novou sadu s opravenými cestami.


## 2.31.0 – Pozvolný přechod vegetace do skal



Na stávajícím terénu použijte **Upgrade Terrain • Grass & LowGround**. V **Geo-Scatter Vertex Groups** má každá maska vlastní nastavení a **Preview Mask**. Bílá znamená váhu 1, černá váhu 0. Šedá místa dávají nižší váhu. Skutečný počet rostlin závisí i na nastavení rozptylu v Geo-Scatteru.



- **Celková hustota** násobí váhu celé masky. Hodnota 0,7 ponechá 70 % původní váhy. Výchozí hodnota je 1. Stávající nastavení LowGround se zachová.

- **Plynulý přechod do Rock** je po aktualizaci zapnutý. Vypnutím se u dané masky vrátíte ke starému ostrému ořezu. **Přesah do skal** udává konec vegetace vůči hraně skály. **Šířka přechodu** určuje, na jaké vzdálenosti váha klesne k nule. Při výchozím přesahu 0,30 m a šířce 0,80 m začne vegetace řídnout 0,50 m před hranicí a skončí 0,30 m uvnitř. Záporný přesah vytváří odstup.

- Hranice se hledá mezi vrcholy na začátku skalní masky včetně sutě a skalních výchozů. Vzdálenost se měří v místních souřadnicích terénu k nejbližšímu vzorku hranice. Jemnost závisí na hustotě sítě. Na terénu bez hranice se použije plné pokrytí země nebo nulové pokrytí souvislé skály.

- **Šum hustoty** je volitelný. Při síle 0,4 šum ubere nejvýše 40 % aktuální váhy. Vyšší měřítko vytváří menší skupiny. Seed mění jejich polohu. Pod **Tvar přechodu šumu** můžete změnit interval, plynulost i převrácení.

- **LowGround** má dál vlastní limit výšky a sklonu. Pokud maska končí dříve, zkontrolujte **Omezení sklonu**. Obě masky respektují vodu, cesty a ručně vymazaná místa. U ručně přidaného Rock Outcrop má přednost společný odstup. Pro přesah přímo na výchoz jej nastavte na nulu.

- Materiál Rock se nemění. Pro starší převedenou kopii mesh vytvořte novou kopii z generátoru.



## 2.30.0 – Vyhlazení skal a svahů



Po instalaci vyberte původní generátor a stiskněte **Upgrade Terrain • Smooth Slopes**. Ve verzi 2.29.0 byly plochy již hladce stínované. Teď můžete v panelu **Adaptive Terrain Topology** zvlášť upravit stínování i skutečný tvar povrchu.



- **Shade Smooth** plynule stínuje sousední plochy terénu. Výchozí stav je zapnuto. Přepínač funguje i při vypnutém zahuštění a neovlivní vodní plochu.

- **Slope Rounding** mění výšku vrcholů na zahuštěných svazích podle 16 okolních výšek původní mřížky. Výchozí síla je 0,75. Pro ostřejší útesy zkuste 0,3 až 0,5. Nula zachová tvar z verze 2.29.0. Hodnota 1 použije celý vypočtený posun.

- **Preview Topology** ukazuje zahuštěné plochy. Modré oblasti bez zahuštění zůstanou v původním tvaru s výjimkou sdílených vrcholů na jejich okraji. Zahuštění musí být zapnuté, aby se Slope Rounding projevilo.

- Zaoblení nepřidává další vrcholy. Probíhá před výpočtem masek, takže se lokálně může změnit rozmístění vegetace nebo hranice materiálu. Cílová délka hran se vyhodnocuje před zaoblením. Již převedený mesh je potřeba znovu vytvořit z generátoru.

- Výchozí limit reliéfu zůstává 5 %. Při přechodu z verze 2.29.0 není potřeba znovu aplikovat materiály. Pro porovnání detailu sledujte tentýž výřez v bočním světle a měňte pouze Slope Rounding.



## 2.29.0 – Zahuštění strmých svahů a návrat k 5 %



**U stávajícího generátoru** vyberte původní terén, použijte **Upgrade Terrain • Adaptive Topology** a pak **Apply Materials**. Výchozí **Limit reliéfu (%)** je opět **5 %** ve všech Custom Materials včetně globálních vrstev. Ručně zadané hodnoty včetně 0 zůstávají zachované. K původnímu nastavení 5 % se u jednotlivé vrstvy vrátíte přes pravé tlačítko na hodnotě a **Reset to Default Value**. Limit je horní hranice. Pokud už materiál vytváří menší posun, samotné zvýšení limitu jej nezvětší.



**Adaptive Terrain Topology** najdete hned pod Adjustments. Zahuštění je ve výchozím stavu zapnuté. Generátor po erozi a tvarování skal vyhledá dlouhé strmé hrany a rozdělí je na obou stranách. Dotčené plochy rozdělí na trojúhelníky. Ostatní části si ponechají čtyřúhelníky. Vypnutím získáte původní mřížku.



- **Sklon hrany od** určuje minimální sklon vůči vodorovné rovině. Výchozí hodnota je 45°.

- **Cílová délka** určuje, které hrany rozdělit. Nula počítá automaticky s 1,5násobkem větší rozteče mřížky v osách X a Y. Menší kladná hodnota znamená hustší síť.

- **Počet průchodů** je standardně 4. **Max. nových vrcholů** je 300 000 navíc k základní mřížce. Pokud se další průchod nevejde do limitu, vynechá se celý. Některé hrany tak mohou zůstat delší.

- **Preview Topology** ukáže ve viewportu původní síť modře. Tyrkysová, zelená, žlutá, červená a fialová označují průchod 1 až 5, který danou plochu naposledy rozdělil. Náhled ukončíte přes **End Topology Preview**.

- Nové body leží na původních hranách. Zvětší počet vzorků pro skutečný displacement. Podrobnosti samotné výškové mapy určuje rozlišení **Vertices X/Y**. Pro jemný detail v Cycles lze dál používat **Adaptive Subdivision**.

- Masky Grass a LowGround se vyhodnotí na výsledné síti. Po změně topologie se může změnit rozmístění vegetace. Vyšší hustota také zvýší nároky na paměť při převodu s dalšími úrovněmi dělení. Již převedený mesh se nezmění, novou kopii vytvoříte z generátoru.



## 2.28.2 – Limit reliéfu ve všech Custom Materials



Po aktualizaci vyberte původní terén a jednou stiskněte **Apply Materials**. Výchozí limit je **1 %** pro Rock, Beach, LowGround, Lowlands, Highlands i globální vrstvy. Dříve ručně uložené hodnoty zůstávají zachované.



- V každé vrstvě najdete **Displacement a Bump → Displacement vrstvy → Limit reliéfu (%)**. Hodnota 0 limit vypne. Úprava se projeví ihned po prvním Apply Materials.

- Limit se počítá z kratší strany dlaždice podle rozměrů terénu při Apply Materials a Scale X/Y vrstvy. U terénu 30 × 30 m a měřítka 20 × 20 znamená 1 % rozsah 1,5 cm. Dodatečné mapování uvnitř zdrojového materiálu výpočet nemění. Celkový násobek displacementu se aplikuje až po limitu.

- Funguje s Auto, Original i Triplanar. Výškové mapy se stálým Scale, šum a převod Bump na displacement používají společný rozsah na vrstvu pro výšková data 0 až 1. Zdroj i přidaná výška se zeslabují ve stejném poměru. U vlastních vektorů nebo řízeného Scale či Midlevel se omezuje délka výsledného posunu. Samotné stínování Bump a konstantní offset bez výškové mapy se nemění.



## 2.28.1 – Svislé čáry na strmých skalách



Vyberte původní terén a jednou stiskněte **Apply Materials**. Není nutné znovu vybírat obrázky ani přidávat vrstvy. Dříve převedená samostatná kopie Mesh se tím nezmění.



- Triplanar používá polohu a normálu povrchu před posunem v Cycles. Apply Materials přidá do větve terénu dva vektorové atributy tsg_surface_position a tsg_surface_normal. Hodnoty se mění s terénem. Vlastní zdrojové materiály zůstávají beze změny.

- **Rock → Displacement a Bump → Limit reliéfu (%)** omezí rozsah původního displacementu na 5 % kratší strany dlaždice. Při rozměrech 30 × 30 m a Scale X/Y 20 je to 7,5 cm pro výšková data v rozsahu 0 až 1. Limit používá stejný násobek na celou vrstvu, takže nezarovnává jednotlivé vrcholy. Hodnota 0 limit vypne. Pro silnější reliéf zkuste 7 až 10 %.

- Limit se vztahuje na triplanární Rock s obrázkem připojeným přímo do Height uzlu Displacement a pevným Scale. Řídí se rozměrem dlaždice v addonu před případným dalším mapováním ve zdrojovém materiálu. Celkový násobek displacementu se uplatní až po něm. Vlastní vektorové posuny, procedurální mapy a ostatní oblasti limit nemění.

- U adaptivního dělení v režimu Pixel se zobrazí výsledná velikost po započtení násobků scény. Pokud se na záběru zblízka stále objevují ostré klíny, zkuste 4 px a podle potřeby 2 px. Menší hodnoty zvyšují spotřebu paměti. Doplněk sám nastavení dělení ani globální nastavení scény nemění.



## 2.28.0 – Projekce skal na strmých svazích



Po aktualizaci vyberte původní terén a jednou klikněte na **Apply Materials**. Vrstvy i nastavení masek zůstanou v projektu. Zdrojové materiály se neupravují.



- V **Custom Materials → Rock** použije volba **Projection → Auto** pro opakovatelné obrázkové textury projekci **Triplanar**. Materiál se promítá ze tří stran podle směru povrchu. Výška terénu neovlivňuje velikost vzoru.

- V ostatních oblastech zachová **Auto** původní mapování. Pokud na skálu zasahuje vrstva Lowlands nebo Highlands, lze pro ni nastavit **Triplanar** samostatně. **Original** vždy vrátí původní projekci.

- Scale X a Scale Y řídí opakování na každé projekční rovině. U čtvercového terénu 30 × 30 m a měřítka 20 × 20 se při výchozím mapování vzor opakuje po 1,5 m. Rotation Z otáčí kresbu uvnitř jednotlivých rovin. Základem měřítka jsou Size X a Size Y při Apply Materials. Po změně rozměrů můžete tímto tlačítkem přepočítat velikost dlaždic. Pro změnu samotné výšky to není třeba.

- Projekce pracuje v lokálních jednotkách objektu. Při nerovnoměrném Object Scale se měřítko ve scéně změní. Výšku krajiny měňte přes Shape → Height. Globální úpravy UV terénu se na triplanární souřadnice nevztahují.

- Podporovány jsou opakované ploché obrázky s implicitním UV, UV Map a Texture Coordinate (UV nebo Generated), včetně běžného Mapping, přesměrování a jednoduchých vektorových úprav. Normálová mapa zapojená přímo do Normal Map v režimu Tangent dostane orientaci podle promítané roviny. Stejnou projekci používá také přídavná heightmapa vrstvy.

- UDIM, obrázky bez opakování a vlastní složité souřadnice si zachovávají svou projekci. Materiály s Object a BOX používají vlastní mapování, násobek vrstvy se nově uplatní i ve svislé ose. Triplanar používá tři vzorky jednoho obrázku, což může zpomalit náhled na složitých materiálech.



## 2.27.0 – Geo-Scatter Vertex Groups



Nový terén nabízí dvě skupiny. U existujícího generátoru jednou klikněte na Upgrade Terrain • Grass & LowGround. Aktualizace vymění uzlovou skupinu generátoru a převezme odpovídající vstupy a materiál. Případné vlastní úpravy uvnitř Geometry Nodes si předem zálohujte.



- GeoScatter_Grass používá dosavadní výpočet. Zachovává vyloučení vody, cesty, skal a ručně vymazaných míst.

- GeoScatter_LowGround vychází z Grass a omezuje vegetaci výškou a sklonem. U cesty nechává volné i plochy dotýkající se jejího okraje. Hodnoty přechodu u vody a odstupu od cesty v Grass platí pro obě skupiny.

- Preview Mask ukáže ve viewportu výsledné váhy. Bílá znamená maximální váhu, černá nulovou. V Solid nebo Wireframe se zapne Material Preview. Tlačítkem End Mask Preview se vrátíte k povrchu. Náhled vegetace nezasahuje do finálního renderu ani do převodu přes Convert Terrain to Mesh.

- Přizpůsobit terénu odhadne výšku a šířku přechodu z aktuální krajiny. Použijte po větší změně výšky či po změně presetu. Převzít z textury LowGround jednorázově zkopíruje výšku, sklon a případný šum právě vybrané vrstvy. Hustota zůstane samostatná. Další změny vegetace neupraví texturu.

- Nastavte Plné pokrytí do (m), Přechod do kopců (m) a Omezení sklonu. Volitelný Šum umožní nepravidelné ostrůvky. Jeho výchozí hodnoty odpovídají šumu u materiálů. Maska se počítá ve vrcholech, takže příliš jemný šum může vyžadovat hustší mřížku terénu.

- V Geo-Scatteru zvolte v systému vegetace příslušnou vertex group. Při převodu na mesh se váhy přenesou. Již převedený mesh se sám nezmění. Vraťte se k původnímu generátoru přes Back to Generator, aktualizujte jej a po úpravách vytvořte novou kopii.

- Staré skupiny se při aktualizaci zachovají kvůli existujícím systémům. Pokud už je nepoužíváte, tlačítkem Ponechat jen Grass a LowGround můžete odebrat staré prázdné skupiny generátoru. Příkaz je dostupný jen u nesdíleného prázdného základního meshe. Zamčené a vlastní skupiny zůstanou zachované. Interní atributy pro materiály a nativní Asset Scatter zůstávají dostupné.



## 2.26.0 – Custom Material LowGround



V existující scéně vyberte generovaný terén a stiskněte Apply Materials. Původní vrstvy a jejich hodnoty zůstanou zachované. Geometrii není nutné generovat znovu.



### Textura na dně údolí



1. Mezi Custom Materials Lowlands a Custom Materials Highlands rozbalte Custom Material LowGround. Přes + přidejte materiál nebo načtěte sadu PBR. Další vrstvy můžete libovolně míchat, přesouvat, kopírovat a vypínat.

2. Pokud jste hranici ještě nenastavili, první + odhadne výšku a šířku přechodu ze spodní části výškového rozložení terénu. Po změně krajiny použijte Přizpůsobit terénu. Tím se přepočítají jen dvě výškové hodnoty.

3. Plné pokrytí do (m) určuje místní výšku, od které začne váha oblasti klesat. Přechod do kopců (m) je výškový rozdíl, po němž textura zcela zmizí. Při výšce 0,30 m a přechodu 0,50 m už od 0,80 m LowGround nepůsobí. Zdrojem je geometrie terénu před displacementem materiálu.

4. V Omezení sklonu se výchozí síla snižuje od 15° do 30°. Oblasti skal, výchozů, silnice, dna a pobřeží potlačují LowGround podle svých masek. Další směšování vrstev ani Solo nepřekročí hranice oblasti.

5. Solo ukáže materiál bez jeho vnitřní masky. Preview Mask zobrazí průnik vrstvy s oblastí. Pro souvislou texturu v rámci nížin vyberte u vrstvy Celá plocha. LowGround lze vybrat i v nabídce Terénní maska → Oblast u dalších vrstev.



Lowlands zůstává samostatný. Pro souvislý podklad včetně vrcholků nastavte jeho první vrstvě Celá plocha, Mix Strength 1 a zapněte Souvislý podklad. LowGround tento podklad nenahrazuje mimo svou oblast.



### Výchozí maska nových vrstev



Šum, Od 0,40, Do 0,50, Přesah přechodu 0,15, Smoother, Obrátit masku vypnuto, Nepravidelnost přechodu 1,00, Měřítko šumu 0,50, Detail šumu 1,00, Noise Seed 1, Terénní maska Bez omezení. Nastavení platí od první vrstvy ve všech oblastech. Tlačítko se zahnutou šipkou vedle pole Maska přenese tyto hodnoty na vybranou starší vrstvu. Kopie vrstvy přebírá její nastavení. Chcete-li pro více vrstev různé vzory šumu, změňte jejich Noise Seed.



## 2.25.0 – Surface Detail & Mesh



Po aktualizaci vyberte původní terén a pro starší vlastní vrstvy jednou stiskněte Apply Materials. Nový panel najdete v záložce Terrain pod Custom Materials Highlands.



### Reliéf v Cycles



1. V panelu Surface Detail & Mesh zvolte Enable Adaptive Subdivision • Cycles. Aktivuje Cycles, přidá nebo použije poslední Subdivision Surface a u připojeného displacementu zapne kombinovaný režim, pokud byl dosud aktivní pouze Bump. Nový modifikátor používá Simple, 2 px a úroveň 0 pro běžný viewport. Nižší hodnota v pixelech znamená jemnější dělení a vyšší spotřebu paměti. Nastavení v části Cycles • celá scéna ovlivní i další objekty.

2. Pro změnu obrysu v renderu zvolte Displacement and Bump nebo Displacement Only. Bump Only upravuje pouze normály. Sílu výsledného displacementu vlastních vrstev nastavíte v panelu společně. U výchozího stylu se při aktivaci použije výška jeho procedurálního povrchu.

3. Ve vybrané vrstvě otevřete Displacement a Bump. U přímého uzlu Displacement umí dodatečný Bump použít stejný připojený vstup Height včetně mapování. U přímého Bump na vstupu Normal povrchu lze použít Výška z Bump → Displacement. Výchozí zdrojové materiály se neupravují. Složité uzlové skupiny mohou vyžadovat samostatnou výškovou mapu.

4. Pokud máte pouze normal mapu, vyberte výškovou mapu (Non-Color) nebo procedurální šum. Přídavný displacement se sčítá se zdrojovým. Pokud používáte stejnou výšku dvakrát, nastavte sílu původního displacementu na 0. Dodatečný Bump je volitelný.



### Převod na mesh



- Mesh vytvoří editovatelnou kopii aktuální viewportové geometrie bez modifikátorů. Reliéf z materiálu zůstane v shaderu.

- Mesh + Adaptive ponechá na kopii poslední aktivní adaptivní Subdivision Surface pro další render.

- Mesh + Displacement v samostatné dočasné scéně Cycles na CPU vyhodnotí výsledný vektor displacementu materiálu terénu včetně mixu vrstev. Zapíše jej přímo do vrcholů a na kopii odpojí výstup Displacement, aby se reliéf nepřičítal podruhé. Samostatné uzly Bump a Normal Map zůstanou v materiálu. Voda se neposouvá. Tato volba vyhodnotí připojený výstup Displacement i v režimu Bump Only.

- U pevného meshe se neukládá rozdělení podle pohledu kamery. Dělení 0 použije stávající síť, každá další úroveň rozdělí čtyřúhelníky na čtyři. Začněte na 0 nebo 1. Jemnější kresba než rozteč vrcholů se v geometrii nemusí projevit. Velká síť a mnoho 8K map mohou vyžadovat značné množství RAM.

- Kopie zachová UV a váhy Geo-Scatter z terénu před materiálovým posunem. Externí scatter systémy se automaticky nepřesměrují. Původní generátor je standardně skrytý ve viewportu i renderu. Back to Generator kopii skryje a vrátí vás k originálu. Oba objekty zůstanou v souboru.



## 2.24.2 – Aktualizace materiálů a Solo



Po instalaci ve starší scéně vyberte terén a jednou klikněte na Apply Materials. Geometrie ani nastavení vrstev se nemusí vytvářet znovu.



- Při výběru materiálu, načtení PBR map, přesunu, kopírování nebo odstranění vrstvy se materiál aktivního terénu po krátké prodlevě automaticky přestaví. Nechte terén vybraný v Object Mode do dokončení změny. Pokud přepnete objekt dřív nebo se aktualizace nezdaří, panel zobrazí výzvu k Apply Materials. Stejné tlačítko použijte po ručních úpravách zdrojových uzlů v Shader Editoru.

- První řádek je podklad. Další vrstvy v seznamu ho postupně překrývají. Při plném překrytí se u vybrané vrstvy zobrazí upozornění. Pro mix tří materiálů nastavte prvnímu Celá plocha a sílu 1. Dalším dvěma nastavte Šum, odlišný Noise Seed a například Mix Strength 0,5.

- Solo ukáže v dané oblasti zvolený materiál s plnou silou bez jeho vlastní masky. Ostatní oblasti terénu zůstanou aktivní. Tlačítko Ukončit Solo vrátí původní mix. Změna viditelnosti nebo pořadí vrstvy také ukončí Solo. Před finálním renderem zkontrolujte, zda Solo nezůstalo zapnuté.



## 2.24.1 – Souvislý podklad mezi oblastmi



Ve starší scéně vyberte terén a klikněte na Apply Materials. Terén nemusíte generovat znovu.



- V Custom Materials Lowlands je nová volba Souvislý podklad. První přiřazený materiál nížin s maskou Celá plocha vyplní i místa mezi oblastmi. Pro plné krytí nastavte Mix Strength na 1 a kombinaci masek vypněte nebo použijte průnik se stejnou oblastí Lowlands. Další materiály nížin stále respektují hranice nížin.

- Volba je ve výchozím stavu zapnutá. Pokud máte z dřívější verze vlastní Ground nebo Lowlands v původním samostatném poli, zachová se jeho nastavení. Chcete-li omezit první materiál jen na nížiny, vypněte Souvislý podklad.

- Průnik s vlastní maskou oblasti se počítá pouze jednou. Ostatní kombinace masek zůstávají dostupné.

- Pod částečně zakrytými vrstvami Rock a Beach prosvítá povrch z předchozích oblastí, pokud nemáte vlastní původní materiál dané oblasti. Pokud chcete pokrýt celou oblast skal, prvnímu materiálu Rock nastavte masku Celá plocha. Další vrstvy můžete míchat pomocí šumu nebo výšky.



## 2.24 – Seznamy materiálů jako v Island Generatoru



V Custom Material Rock, Custom Material Beach, Custom Materials Lowlands a Custom Materials Highlands je ihned vidět seznam se čtyřmi tlačítky vpravo. Pláž se objeví po zapnutí Water → Show Water.



1. Klikněte na + a pod seznamem vyberte materiál ze scény nebo načtěte PBR mapy ikonou složky. První vrstva nové oblasti má plné pokrytí.

2. Dalším + přidejte další vrstvu. Výchozí šum a Mix Strength 0,5 umožňují prosvítání podkladu. Parametry se upravují pro vybraný řádek.

3. Šipkami měňte pořadí, tlačítkem − odeberte položku. Spodní položky překrývají předchozí. Ikona vedle výběru materiálu vytvoří kopii.

4. Výběr materiálu a změny seznamu potvrďte přes Apply Materials. Síla mixu, viditelnost, měřítko, rotace a masky potom reagují přímo na úpravy.



Mixovat vlastní materiály zapíná a vypíná celý seznam dané oblasti. Režim povrchu v Cycles je společný pro celý terén. Počet vrstev nemá pevný limit v doplňku. Složitější materiály zvyšují nároky na paměť a kompilaci shaderů.



Původní přiřazené materiály z pevných polí jsou pouze u starších nastavení ve sbalené sekci Původní podklad. Nové vrstvy se přimíchávají nad ně. Při přechodu z verze 2.23 není třeba znovu generovat terén.



---



## 2.23 – Materiály podle krajiny a maska trávy



Po instalaci ve starší scéně vyberte původní terén a v panelu Terrain stiskněte **Upgrade Terrain · Grass & Materials**. Tím se aktualizuje uzlová skupina Geometry Nodes. Starší materiálové sloty zůstanou vyplněné. Vrstvy z původního společného seznamu najdete pod **Custom Materials Lowlands → Existing Global Materials**. Tyto vrstvy se stále aplikují napříč celým terénem. Pro omezení staré vrstvy na konkrétní oblast ji v původním seznamu vypněte a její zdroj vyberte v požadované oblasti.



### Materiály



- **Custom Material Rock** obsahuje Rock A, Rock B, jejich původní míchání, další skalní vrstvy, sklon a suť. Samostatný Rock Outcrop má vlastní materiály.

- **Custom Material Beach** se objeví při zapnutém Water → Show Water. Řídí pás pláže, mělčinu a podvodní dno. Vypnutím vody se nastavení uchová.

- **Custom Materials Lowlands** řídí nížiny, jejich výšku a sklon. Pod Runoff Channels najdete odtokové rýhy. Ground & Shared Settings obsahuje základ povrchu, společné UV, adaptivní dělení a obnovení původního materiálu.

- **Custom Materials Highlands** řídí povrch ve výškách a výškový přechod.

- Materiály cest a ručně malované vrstvy mají vlastní mapování v Roads a Paint & Scatter.



Vyberte základní materiál oblasti a klikněte na **Add Material**. Další materiál vyberte ze scény nebo načtěte přes ikonu složky ze sady PBR. Tlačítkem **Apply Materials** potvrďte výběr, změnu pořadí, odebrání nebo nové načtení upravených zdrojů. Tlačítko aktualizuje celý materiál terénu. Pro rychlou kontrolu použijte Preview Mask. Před finálním renderem náhled vypněte.



Přidaná vrstva používá ve výchozím stavu šum. Pro jemnější rozložení zvyšte měřítko šumu, pro větší souvislé plochy ho snižte. Noise Seed změní rozmístění skvrn a Mix Strength upraví sílu přimíchání. Scale X/Y a Rotation Z mění kresbu materiálu. Vrstvy se míchají v pořadí seznamu a celá směs dostane společnou masku oblasti z Coverage & Transitions. U nížin a výšin lze základ nechat prázdný, v tom případě prosvítá předchozí povrch.



### Geo-Scatter Vertex Groups



V Geo-Scatteru použijte **GeoScatter_Grass**. Tráva roste i ve výšinách. Automaticky se vynechají skalnaté svahy, skalní výchozy, suť, zaplavené části a cesty včetně přechodu a nastaveného odstupu. U vody se uplatní Shore fade a ochranný okraj při břehu. Ručně malované výluky trávy fungují dál. Pro samostatný porost pouze v nížinách použijte **GeoScatter_Lowlands**.



---



## Historie předchozích verzí



## 2.22 – Masky vlastních materiálů



V Terrain → Texture Layers → Custom Material Layers vyberte vrstvu a její materiál. Po instalaci na starším terénu jednou použijte Apply Texture Layers. Stejným tlačítkem potvrďte duplikování nebo změnu seznamu. Kopie sdílí zdrojový materiál, nastavení masky a reliéfu má vlastní.



- Vzdálenost od objektu měří vzdálenost od jeho počátku v jeho lokálních jednotkách. Pro kruh v rovině XY použijte Empty bez rotace se Scale 1 a zapněte Ignorovat výšku. Poloměr vymezuje plné pokrytí, šířka přechodu jeho doznění. Pohyb objektu posouvá i masku.

- Obrázek / RGBA používá UV terénu. Vyberte jas nebo samostatný kanál. Pro číselné masky doporučujeme Non-Color. Bez vybraného obrázku nebo středu příslušná vrstva zůstane skrytá.

- Terénní maska umožňuje průnik (násobení), odečtení nebo sjednocení (maximum). Například u zeminy kolem kamene vyberte Odečíst a Road. Při volbě Celá plocha a Průnik lze přímo vybrat Lowlands nebo Runoff. Dostupnost oblasti závisí na vytvoření dané masky v terénu.

- Náhled masky zobrazuje v Material Preview i v renderu pokrytí aktivní vrstvy včetně Mix Strength před překrytím dalšími vrstvami a Rock Outcrop. Před finálním renderem jej vypněte.



## 2.21 – Vlastní materiálové vrstvy



V Terrain → Texture Layers otevřete Custom Material Layers. Tlačítkem + přidejte vrstvu, vyberte vlastní materiál a stiskněte Apply Texture Layers. Stejným tlačítkem potvrďte změnu pořadí, odebrání vrstvy nebo úpravu zdrojového shaderu. Pozdější položky překrývají předchozí. Síla mixu, viditelnost, měřítko X/Y, maska a reliéf se po aplikaci mění přímo v materiálu. Pokud několik terénů sdílí jeden materiál, na vybraném terénu nejprve stiskněte Apply Texture Layers.



Maskovat můžete podle lokální výšky, sklonu ve stupních, šumu či pojmenovaného atributu. Například pro tmavší půdu v odtokových rýhách zvolte Atribut / Vertex Group a zadejte tsg_layer_runoff. Bump & Displacement zachová reliéf zdrojového materiálu nebo umožní přidat vlastní výškovou mapu či procedurální šum.



## 2.20 – Hřebeny, pahorkatina, odtok a export terénu



Heightmap Generator nabízí Classic, River Valley, Alpine Ridges a Rolling Hills. V Alpine Ridges lze přiřadit vlastní osu nebo ji kreslit přes Ridge Shape → Draw Ridge. Bez křivky vede hlavní hřeben středem. Crest height určuje přidanou výšku, Ridge width šířku základny a Crest sharpness ostrost. Detail Seed mění jemné členění.



Runoff incision nastavuje maximální hloubku odtokových rýh. Voda je vedena k nejstrmějšímu z osmi nižších sousedů a maska odráží velikost přítoku. Tok končí v lokálních prohlubních. Pro vlastní materiál použijte Texture Blend Masks → Runoff Channels. Skupina GeoScatter_Runoff a její hustota jsou určeny k rozmístění assetů. U staršího terénu nejprve použijte Upgrade Terrain for Runoff.



Export Final Terrain vzorkuje geometrii viditelnou ve viewportu shora v místních souřadnicích, s vypnutou vodní rovinou generátoru. Rozlišení 256 až 4096 je nezávislé na zdrojové mapě. Černá značí nejnižší a bílá nejvyšší vzorkovanou výšku, hodnoty MinZ a MaxZ jsou v textových polích PNG. Mimo půdorys povrchu se použije černá. Displacement vyhodnocovaný až při renderu ve výsledku zahrnutý není.



## 2.19 – Uspořádání panelu Terrain



Generate Terrain je první akce. Po vygenerování terénu následují základní tvarové parametry, Heightmap Generator, Texture Layers, Texture Blend Masks, Water, Roads, Rock Outcrop, Paint & Scatter a Geo-Scatter Vertex Groups. Předvolby jsou ve Styles & Presets, převod na mesh v Shape a nastavení materiálu hladiny ve Water.



## 2.18 – Říční údolí



V Heightmap Generator vyberte River Valley. Bez křivky vede údolí středem terénu. V Valley Shape přiřaďte osu bez bevelu, nebo použijte Draw Valley / Curve Pen. Nastavte šířku dna, jeho hloubku pod místní nulou a strmost svahů. Po kreslení klikněte na Back to Terrain. Po externí úpravě křivky obnovte náhled přes Generate Heightmap. Při exportu se mapa údolí přepočítá. Detail Seed mění tři nejjemnější vrstvy šumu, hodnota 0 obnoví původní detaily.



## 2.17 – Povrch cesty



V Roads → Road Surface přiřaďte Road A a Road B a použijte Apply Texture Layers. Patch size řídí velikost skvrn, Road B strength sílu druhého materiálu. Favor shoulders při 0 míchá podle šumu, při 1 výhradně podle vzdálenosti od osy cesty. U staršího terénu použijte Upgrade Terrain for Road Shoulders.



## 2.16 – Dva materiály pro skalní svahy



V Texture Blend Masks → Rock vyberte Rock A a volitelný Rock B. Apply Texture Layers vytvoří jejich mix uvnitř skalní masky. Patch size mění velikost oblastí v místních jednotkách terénu. Rock B strength v rozsahu 0 až 1 ovládá sílu druhého materiálu. V Texture Layers → Mapping lze pro Rock B samostatně nastavit měřítko a rotaci.



## 2.15 – Materiál nížin



V Texture Blend Masks → Lowlands vyberte materiál nebo načtěte PBR mapy a klikněte na Apply Texture Layers. U starších terénů použijte Upgrade Terrain for Lowland Textures. Full below používá místní výšku terénu. Height fade a Slope fade změkčují horní okraj a přechod do svahu. Edge variation posouvá výškovou hranici v metrech, Patch size řídí velikost nepravidelností. Strength mění sílu krytí.



## 2.14 – Generátor výškových map



V panelu Terrain → Heightmap & Thermal Erosion nastavte seed, výšku hřebenů, hloubku údolí a rozlišení. Generate Heightmap nastaví mapu jako základní výšku terénu. Další změny parametrů se projeví přímo v náhledu. Export 16-bit PNG uloží zdrojovou mapu před erozí a dalšími vrstvami. Pro stejné výšky po importu použijte původní Height range a Zero level.



# Terrain Styles Generator Pro 2.13.0 pro Blender 5.3



## Ručně malované vrstvy a rozmístění vlastních modelů



Nainstaluj ZIP přes **Edit → Preferences → Get Extensions → Install from Disk**. Na terénu z verze 2.12 nebo starší klikni na **N → Terrain → Upgrade Terrain for Painted Layers**. Nový terén má nástroje přístupné rovnou.



1. V **Terrain → Paint & Scatter** vyber štětec podle tabulky. Doplněk otevře režim **Weight Paint** na pomocné mřížce kopírující tvar terénu. Při prvním použití můžeš nastavit **Paint grid (long side)**. Výchozích 161 bodů na delší straně dává na 30 m přibližně 19 cm mezi body.

2. V režimu **Weight Paint** nastav štětci **Weight** na 1 pro plný účinek nebo 0 pro vymazání. Mezihodnoty vytvoří měkký přechod. Kanál můžeš přepnout přímo v záložce Terrain. Po práci zvol **Back to Terrain**. Prázdné kanály mají nulovou váhu.



| Nástroj | Výsledek |

| --- | --- |

| **Remove grass** | Místně zeslabí stávající skupinu `GeoScatter_Grass`. V systému trávy ponech stejnou skupinu a vypnuté **Reverse**. |

| **Place stones** | Vytvoří hustotu kamenů ve skupině `GeoScatter_Painted_Stones`. Bere ohled na vodu a na masku cesty včetně nastaveného odstupu. |

| **Place plants** | Vytvoří `GeoScatter_Painted_Plants`. Váhu štětce násobí konečnou maskou trávy včetně výchozů, vody, cesty a ručního ubrání trávy. |

| **Blend material** | Namaluje vlastní povrch. V **Texture Layers → Painted Surface (optional)** přiřaď materiál nebo načti PBR mapy a stiskni **Apply Texture Layers**. Při prvním sestavení vrstev lze do **Ground** přiřadit dosavadní základní materiál. Skládání používá také masky břehu, cesty a skalního výchozu. |



Pro štěrkovou mýtinu namaluj **Blend material** a zapni **Painted surface clears grass**. Potom pomocí **Place stones** vyznač jen místa pro větší kameny. Pro hlínu pod trávou nech volbu pro vyloučení trávy vypnutou. Přepínač **Use painted masks** vypne účinek všech čtyř malovaných kanálů pro porovnání.



V Geo-Scatteru používej jako emitor původní objekt terénu. Tahy se ukládají do pomocného objektu v souboru .blend. **Back to Terrain** jej skryje a při dalším malování se jeho tvar přizpůsobí současným horám. Malba drží relativní polohu v půdorysu i po změně rozlišení, rozměrů nebo mapování textur. **Create Mesh Copy** zapíše výsledné scatterové skupiny do kopie. Pomocnou mřížku ponech v souboru pro další editaci.



### Rozmístění modelů přímo z panelu



V **Paint & Scatter → Native asset scatter** zvol do **Asset** vlastní mesh ze scény a do **Distribution** malovanou nebo procedurální skupinu. Pro první zkoušku můžeš bez malování vybrat **Grass** na suchém terénu nebo **Shore Stones** u vody. Klikni **Add Asset Scatter**. Vznikne samostatný objekt s instancemi. V jeho panelu nastav hustotu na místní m² terénu, rozsah velikostí, seed a zarovnání ke svahu. Počátek zdrojového modelu určuje místo dotyku se zemí. Původní model lze umístit mimo záběr. **Back to Terrain** tě vrátí k malování. Pro druhý model vytvoř další vrstvu. Vrstvu instancí můžeš kdykoli vybrat v Outlineru nebo smazat jako běžný objekt.



## Výškové mapy, tepelná eroze a suť



ZIP ponech zabalený a v **Edit → Preferences → Get Extensions** vyber z nabídky **Install from Disk**. Na existujícím procedurálním terénu stiskni **N → Terrain → Upgrade Terrain for Painted Layers**. Po převodu má vlastní výšková mapa prázdný vstup a tepelná eroze nula kroků.



1. V **Terrain Library** vyber jednu ze tří náhledových karet. **Alpine Scree** vytvoří členité horské hřebeny se sutí, **Ochre Badlands** okrové skalní stupně a **Basalt Coast** tmavé pobřeží s hladinou. Každý má vlastní paletu, geometrii a nastavení přesunu suti. Přepínač **Keep Material on Apply Preset** zachová při výběru presetu tvůj aktuální povrch včetně PBR vrstev. Výchozí rozměry nového objektu jsou 30 × 30 m.

2. V **Heightmap & Thermal Erosion → Load Heightmap** zvol například šedotónové 16bitové PNG nebo EXR. Import pracuje s červeným kanálem v režimu **Non-Color**. Obrázek pokryje celý půdorys, **Flip Y** obrátí sever a jih. Bez zapnutého **Replace base elevation** se výška přičte k současnému povrchu. Při zapnutém nahrazení a **Map influence = 1** určuje výšku mapa. **Height range = 8 m** a **Zero level = 0,5** převedou černou na −4 m a bílou na +4 m. Měřítko UV materiálů můžeš měnit nezávisle.

3. **Thermal steps** určí počet průchodů přes mřížku. V každém kroku se část výšky přesune po hranách z vyšších bodů do nižších, pokud svah překročí **Talus angle**. Pro začátek zkus 12 kroků, 30° a **Transport rate** 0,8. Nula kroků vrátí původní povrch. Výsledek závisí na rozestupu vrcholů. Pro jemnější svah zvyš **Vertices X/Y**. Postup běží přímo v Geometry Nodes před kreslenými skalními výchozy. Hladina, cesta a masky se vyhodnotí na konečném tvaru terénu.

4. Pod **Texture Layers → Thermal Scree (optional)** vyber vlastní štěrk nebo sadu PBR a klikni na **Apply Texture Layers**. V panelu eroze určuje **Scree material → Threshold (m)** minimální nános pro texturu a **Fade (m)** šířku přechodu. Připravené tři presety už nános zobrazují vlastním odstínem suti.

5. V Geo-Scatteru zvol jako masku **Vertex-Group** skupinu `GeoScatter_Scree` pro nahromaděný materiál nebo `GeoScatter_Thermal_Exposure` pro místa úbytku. Vlastní prahy v části **Geo-Scatter** určují potřebnou tloušťku nánosu či úbytku v metrech. V systému trávy ponech `GeoScatter_Grass`. Viditelná maska suti, skalní svahy a výchozy vyřazují místo z rozmístění trávy. Pro vlastní shader je k dispozici `tsg_thermal_delta` se znaménkem v metrech a `tsg_layer_scree` s vahou 0 až 1.



Pro přenos scény s externí výškovou mapou použij **File → External Data → Pack Resources** nebo přenes i zdrojový obrázek.



## Tři materiály na jednom skalním výchozu



Vyber procedurální terén. U objektu z verze 2.10.1 nebo starší stiskni **N → Terrain → Upgrade Terrain for Painted Layers**. V **Rock Outcrop** vyber materiály ze souboru Blenderu nebo načti vlastní fotografické PBR sady ikonou složky u jednotlivých polí. Potvrď **Apply Rock Materials**. Prázdné úpatí nebo vrchol převezme materiál stěn.



| Materiál | Rozložení | Vertex group pro Geo-Scatter |

| --- | --- | --- |

| **Rock Faces** | Souvislá hornina na stěnách i na odkrytých strmých svazích. | `GeoScatter_Outcrop_Faces` |

| **Talus / Foot** | Suť a drobné kameny ve spodní, mírnější části výchozu. | `GeoScatter_Outcrop_Foot` |

| **Summit** | Zvětralá hornina nebo lišejník na vrcholu a horních římsách. | `GeoScatter_Outcrop_Summit` |



**Foot ends** a **Summit starts** používej jako podíl místní výšky výchozu. Hodnota 0 označuje jeho patu, 1 vrchol profilu. Začni například s 0,36 a 0,66. **Height blend** změkčuje výškové přechody. **Wall slope** určuje sklon, od kterého se začne objevovat souvislá stěna i v oblasti suti či vrcholu. Prahy se přepočítají po celé kreslené křivce. V **Mapping** vyber konkrétní materiál a nastav jeho vlastní **Texture Size X**, **Texture Size Y**, **Rotation Z** a **Displacement Strength**. Plynulé přechody platí i pro displacement.



V systému trávy zvol masku **Vertex-Group → GeoScatter_Grass** s vypnutým **Reverse**. Výchoz a obě masky skalních svahů základního terénu automaticky vynulují trávu na dotčených plochách včetně okrajových polygonů. **Extra grass margin** přidává prostor kolem výchozu pro přesahující trsy. Při nule zůstávají místa pro výsadbu mimo kámen. Souhrnná skupina `GeoScatter_Outcrop` dál pokrývá celý suchý výchoz mimo cestu. Tři dílčí skupiny rozdělují její váhu mezi úpatí, stěny a vrchol. Ručně namalované skály mimo masky generátoru vyžadují vlastní masku.



## Nakreslený skalní hřeben



1. Nainstaluj ZIP přes **Edit → Preferences → Get Extensions → Install from Disk**. Na starším terénu stiskni **N → Terrain → Upgrade Terrain for Painted Layers**. Skála z verze 2.9 si při převodu ponechá původní umístění. Nové terény používají režim **Follow Curve**.

2. Vyber terén a v **Rock Outcrop** klikni na **Draw Rock Ridge**. Přetáhni myší nebo perem po povrchu, kudy má vést hřeben. Další tah přidá další větev nebo samostatnou skálu se stejným nastavením. Klikni na **Back to Terrain**. Pro umísťování jednotlivých bodů použij **Curve Pen** v pohledu shora. Lze také zapnout **Follow Curve** a **Show Rock Outcrop**, přiřadit vlastní středovou křivku bez bevelu do **Ridge Curve** a použít **Apply Rock Materials**.

3. **Ridge Width** je plná šířka výchozu v lokálních metrech. **Height** přidává výšku nad stávající povrch. Zvol **Dome**, **Ridge** nebo **Mesa** pro průřez podél tahu. Tahy se při křížení spojí v jeden útvar. Přesuneš-li kontrolní bod, skála i její váhy Geo-Scatteru se přepočítají. Vyprázdněním **Ridge Curve** kreslený výchoz zmizí. Vypnutím **Follow Curve** se vrátíš k samostatnému výchozu ovládanému přes **Center X/Y**.

4. V **Rock Faces** přiřaď materiál nebo importuj PBR sadu a klikni na **Apply Rock Materials**. **Texture Size X** a **Texture Size Y** mění velikost vzoru nezávisle v osách mapování. Pro dvojnásobně širokou kresbu při původní výšce nastav **X = 2, Y = 1**. Hodnota **0,5** v jedné ose zdvojnásobí počet opakování v tomto směru. Nastavení platí společně pro barvu, drsnost, normály i výšku. Stejné ovladače najdeš i v **Texture Layers → Mapping → Rock Faces**. Materiály z verze 2.10 můžeš upravovat ihned po aktualizaci. Obě pole zohledňují původní společnou velikost i původní měřítka X/Y.

5. Pro skutečný povrchový reliéf použij PBR mapu **Height / Displacement**. Ve stejném panelu klikni na **Enable Adaptive Subdivision (Cycles)**. V režimu **Pixel** začni na **2 px**, pro bližší záběr můžeš vyzkoušet **1 px**. Hustota dělení patří celému objektu terénu. **Displacement Strength** zde řídí pouze skalní materiál. Pro ostřejší tvar úzkého hřebene a přesnější masku trávy přidej základní vrcholy v **Shape → Vertices X/Y**.



## Skalní výchoz na stávajícím terénu



Nainstaluj ZIP přes **Edit → Preferences → Get Extensions → Install from Disk**. Na terénu z verze 2.8 stiskni **N → Terrain → Upgrade Terrain for Painted Layers**. Nový terén má funkci připravenou rovnou.



1. Pro původní způsob umístění vypni **Follow Curve** a použij **Add Rock Outcrop** nebo **Show Rock Outcrop**. **Center X/Y** ho umístí vůči počátku terénu, **Size X/Y** určí celé rozměry půdorysu a **Height** přidá výšku nad místní podklad. **Rotation Z** natáčí tvar. Členitost může skutečný okraj a vrchol mírně posunout.

2. Vyber **Dome** pro zaoblenou skálu, **Ridge** pro hřeben nebo **Mesa** pro plošinu. **Ruggedness** mění členění stěn a obrysu, **Seed** obmění průběh šumu. Pro dlouhý hřeben na terénu 30 × 30 m vyzkoušej **Size X 12 m**, **Size Y 4 m** a **Height 3 m**.

3. V **Rock Faces** vyber existující materiál nebo přes ikonu složky načti sadu PBR. Klikni na **Apply Rock Materials**. Tento krok zachová současný povrch včetně ručně upravených uzlů a přidá do něj přechod ke skále na jeho lokální kopii. Prázdný slot převezme materiál **Texture Layers → Rock** nebo použije procedurální kámen. **Texture edge blend** určuje šířku přechodu jako podíl místního poloměru. Vyšší hodnota nechá okolní povrch pronikat blíž k vrcholu. **Texture Layers → Mapping → Rock Faces** ovládá měřítko X/Y, rotaci textury a sílu displacementu.

4. Pro rozptyl na celém výchozu vyber **GeoScatter_Outcrop**. Pro úpatí, stěny a vrchol použij příslušné skupiny z tabulky výše. V systému trávy nech **GeoScatter_Grass**.



Výchoz zvedá stávající vrcholy ve směru lokální osy Z. To umožní plynulou patu a nezměněnou topologii pro Geo-Scatter. Hodí se pro vyvýšeniny a svahy, převis nebo jeskyně vyžadují samostatnou geometrii. Jemnost siluety určuje **Shape → Vertices X/Y**. Hladina, břeh, sklonové a výškové masky se vyhodnotí podle nového povrchu. Při křížení má cesta a pobřežní vrstva přednost před novou texturou skály. Výškový detail materiálu se přimíchává stejnou vahou jako jeho povrch. **Create Mesh Copy** zapíše všechny scatterové skupiny jako klasické váhy i do kopie.



## Cesta, obnažené skály a tráva



ZIP nainstaluj přes **Edit → Preferences → Get Extensions → nabídka šipky → Install from Disk**. Na terénu ze starší verze stiskni **N → Terrain → Upgrade Terrain for Painted Layers**. Původní systém trávy může dál používat stejnou skupinu.



1. V **Terrain → Roads** vyber do **Road Curve** vlastní středovou křivku bez bevelu nebo použij **Draw Road** a nakresli cestu tahem přímo po povrchu. Dalším tahem přidáš odbočku do stejného objektu. **Curve Pen** slouží k umístění a editaci jednotlivých bodů, nejlépe v pohledu shora (Num 7). Hotový tah zůstane editovatelnou křivkou. Kliknutím na **Back to Terrain** se vrať k jejímu terénu.

2. V **Texture Layers → Road** přiřaď materiál udusané hlíny nebo vyber složkou sadu PBR a klikni na **Apply Texture Layers**. Prázdný slot použije základní hliněný povrch. Máš-li na terénu jediný vlastní materiál, můžeš ho před sestavením přiřadit jako **Ground**. Výsledek posuzuj v **Material Preview** nebo **Rendered**. Křivka vede stopu v lokálních osách XY a stezka kopíruje výšku terénu. V jejím zatopeném úseku se materiál cesty ani skupina pro pěšinu neobjeví.

3. Pro začátek vyzkoušej **Path width** 1,2 m a **Edge fade** 0,35 m. Šířka označuje plné jádro, přechod je na každé straně navíc. Pokud dlouhá stébla zasahují do pěšiny, zvětši **Extra scatter margin** například na 0,2 m. Tím se na každé straně odsune hranice sázení a šířka textury zůstane stejná. U velmi úzké cesty zvyš **Vertices X/Y** tak, aby přes její šířku leželo několik vrcholů.



| Skupina v Geo-Scatteru | Co znamená váha 1 |

| --- | --- |

| `GeoScatter_Grass` | Místo pro trávu. S přiřazenou cestou se odečte maska `Road`, takže zůstanou volné pěšina i vybrané skalní svahy. V systému trávy nech **Reverse** vypnuté. |

| `Road` | Pěšina a obnažené svahy podle **Geo-Scatter Vertex Groups → Rock slopes**. Po vypnutí **Include rock slopes in Road** obsahuje jen pěšinu s jejím okrajem pro scatter. |

| `Road_Only` | Pěšina s okrajem pro scatter, například pro drobný štěrk. Přepínač skály tuto skupinu neovlivní. |



Materiál pěšiny používá vlastní atribut `tsg_layer_road`. Skála zůstává viditelná mimo stopu a její materiálový práh nastavíš v **Texture Blend Masks → Rock**. Odebráním křivky z **Road Curve** se obě silniční skupiny vyprázdní a tráva se přepočítá podle původních pravidel. **Create Mesh Copy** uloží aktuální váhy i do klasických vertex groups pro Weight Paint.



## Rotace textur



V **Texture Layers → Mapping** vyber **All layers** nebo konkrétní vrstvu, třeba **Road** či **Rock**. **Rotation Z (°)** otáčí vzor v rovině mapování. Společný a místní úhel se sčítají. Jestli chceš pootočit jen cestu, nech **All layers** na 0° a nastav úhel ve vrstvě **Road**. Natočení sdílejí mapy barvy, drsnosti a výšky. U importovaných UV sad se otáčí i směr tangentové normály. U staršího složeného materiálu nejprve stiskni **Apply Texture Layers**.



Pro samostatný materiál s UV texturou můžeš místo toho použít **Texture Mapping → UV Rotation Z**. Tento ovladač otáčí samotnou UV mapu terénu kolem jejího středu a působí na všechny materiálové vrstvy, které ji čtou. Pro materiály s Object či Box projekcí použij rotaci v **Texture Layers**.



## Nezávislé masky textur a Geo-Scatteru



Po instalaci ZIPu vyber procedurální terén z verze 2.6 a klikni na **N → Terrain → Upgrade Terrain for Painted Layers**. Tento krok převezme aktuální hodnoty původních společných prahů do obou sad. Existující vrstvený materiál, jeho mapping, adaptivní dělení a názvy skupin zůstanou použitelné. Pro samotný převod masek není potřeba stisknout **Apply Texture Layers**. Původní animované vstupy patří po převodu texturám. Nové scatterové prahy se inicializují na aktuálním snímku.



| Kde nastavovat | Co se změní |

| --- | --- |

| **Texture Blend Masks → Rock** | Sklon, při němž se ukáže skalní materiál a jeho displacement. |

| **Geo-Scatter Vertex Groups → Rock slopes** | Váhy skupiny `GeoScatter_Rock_Slopes` pro rozmístění modelů skal a kamenů. |

| **Texture Blend Masks → Ground → Highlands** | Výška a přechod mezi podkladem a přiřazeným materiálem Highlands. |

| **Geo-Scatter Vertex Groups → Grass and lowlands** | Výškový rozsah nížiny, volitelný sklon a vazba existující trávy na nížinu. |



**Tráva v nížině.** V Geo-Scatteru může zůstat systém trávy na `GeoScatter_Grass`. V **Grass and lowlands** zapni **Limit grass to lowlands**. Při **Full below = 0,8 m** a **Upper fade = 0,4 m** je výšková váha do 0,8 m plná a od 1,2 m nulová. **Limit steep slopes** ji dále zeslabí od zadaného úhlu do svahu. **Limit minimum height** může vynechat také spodní část údolí. Výšky jsou lokální Z od počátku terénu. Tráva nadále dodržuje Grass shore fade a ochranu proti rozptylu do vody. Samostatnou skupinu `GeoScatter_Lowlands` lze použít i s vypnutým přepínačem pro trávu. Prahy skupiny Highlands se nastavují zvlášť, obě skupiny se tedy mohou překrývat.



**Dvě různé hranice břehu.** V **Texture Blend Masks → Beach and shallows** uprav šířku štěrkové textury. V **Geo-Scatter Vertex Groups → Beach and shallows** nezávisle uprav pás pro kameny na souši či pod hladinou. Oba panely mají také vlastní začátek a přechod pro ponořené dno. Hladina, její půdorys a tvar samotného terénu jsou společné fyzické vstupy. Pokud pohneš hladinou, oba typy masek se jí přizpůsobí.



## Měřítko textur a skutečný reliéf v Cycles



Ve scéně z verze 2.5 označ již vytvořený terén a jednou stiskni **N → Terrain → Texture Layers → Apply Texture Layers**. Generátor použije přiřazené zdrojové materiály a sestaví z nich nový společný shader. Terén zůstává živý. Pokud jsi upravoval přímo výsledný složený shader v Shader Editoru, ulož si před sestavením jeho kopii.



1. **Mapping → All layers** nad seznamem materiálů ovládá celou krajinu. Výběrem **Rock**, **Ground**, **Beach**, **Underwater bed** nebo **Highlands** upravíš konkrétní vrstvu. **Scale X/Y** jsou násobky počtu opakování. Hodnota 2 v ose X znamená vzor poloviční šířky, 0,5 znamená dvojnásobnou šířku. Společné měřítko a měřítko vrstvy se násobí. Změny posuvníků na aktivním vrstveném materiálu jsou okamžité.

2. Vlož PBR sadu s mapou **Height / Displacement**, případně vyber Blender materiál s připojeným **Material Output → Displacement**. Pro skálu lze použít **Box / height**, pro klasickou UV sadu **UV / Normal GL**. Barva, drsnost, normálová a výšková mapa používají stejné změny měřítka ve své projekci. V souřadnicích Object / Box zůstává třetí osa Z na původním měřítku.

3. Klikni na **Apply Texture Layers** a potom na **Enable Cycles Adaptive Displacement**. Druhé tlačítko přepne scénu na **Cycles**, nastaví vrstvenému materiálu **Displacement Only** a použije poslední modifikátor **Subdivision Surface**. Nově přidaný modifikátor používá **Simple** a **Pixel Size 2 px**. Existující poslední Subdivision Surface si ponechá své nastavení dělení. Výsledek posuzuj v **Cycles → Rendered** nebo v renderu z kamery.

4. **Displacement Strength** je násobek síly ve zdrojovém materiálu. Hodnota 1 ponechá původní amplitudu, při 0 je posun nulový. Například při importu s Tile size 2 m má uzel Displacement Scale 0,05 m a Midlevel 0,5. Vrstva se Strength 1 tedy může posunout přibližně o ±2,5 cm pro výšku v rozsahu 0–1. Pro detailní záběr můžeš snížit **Pixel Size** ze 2 na 1 px. Menší číslo vytváří hustší síť a zvyšuje spotřebu paměti.



Masky terénu řídí zároveň prolínání povrchů a jejich posunů, včetně mokrého břehu. Geo-Scatter rozmísťuje instance na geometrii vyhodnocené Blenderem před posunem v Cycles. Výraznější nerovnosti, na které mají kameny a tráva dosedat, proto vytvoř v Geometry Nodes. Povrchový displacement se hodí pro jemnější reliéf. **Create Mesh Copy** přenese terminální adaptivní modifikátor na nový objekt a zachová původní síť s váhami pro Geo-Scatter.



Mapování pokrývá UVMap, Texture Coordinate (UV, Generated, Object), Geometry Position a běžné implicitní souřadnice obrazových i procedurálních textur, také uvnitř vnořených shaderových skupin. Externí skripty a vlastní atributy, které počítají své vlastní souřadnice, mohou vyžadovat úpravu ve zdrojovém materiálu. Posuvníky upravují aktivní vrstvený materiál. Pokud jej sdílí více objektů, změna platí pro všechny jeho uživatele.



## Skály, břeh a dno v existující scéně



1. Po instalaci ZIPu vyber původní procedurální terén a otevři **N → Terrain → Upgrade Terrain for Painted Layers**. Tento krok doplní novou skupinu Geometry Nodes a skupiny vrcholů. Zachová materiál, velikost vody, rozlišení a tvar terénu z verze 2.4. U nově vytvořeného terénu je vše už připravené.

2. Otevři **Texture Layers**. Do **Ground** přiřaď hlínu nebo lesní půdu, do **Rock** skálu, do **Beach** drobný štěrk či vlhký písek a do **Underwater bed** tmavší oblázky. Volitelné **Highlands** může mít vlastní materiál, například horskou suť. Každý řádek nabízí existující materiály v souboru a ikonu složky pro osobní PBR sadu.

3. Klikni na **Apply Texture Layers** a přepni viewport na **Material Preview** nebo **Rendered**. Parametry v **Texture Blend Masks** okamžitě mění prolínání vrstev. Parametry v **Geo-Scatter Vertex Groups** ovládají rozptyl. Po výměně vstupního materiálu nebo úpravě jeho uzlů znovu stiskni **Apply Texture Layers**. **Restore Previous Surface** vrátí předchozí povrch.

4. Pro jeden systém mokrých kamenů vyber v Geo-Scatteru terén jako emitor. Zapni masku **Vertex-Group** a vyber **GeoScatter_Water_Transition**. Povol **Show Water**. Pás začne na terénu pod vodou a pokračuje na souš. Původní **GeoScatter_Shore_Stones** je vhodná pro další nezávislý systém kamenů jen na suchém břehu.



### Fotografické textury ze souborů



Přes ikonu složky v řádku vrstvy označ najednou soubory **jednoho materiálu a jednoho rozlišení**. Doplněk rozpozná názvy jako `granite_diff_2k.jpg`, `granite_rough_2k.jpg`, `granite_nor_gl_2k.png` a `granite_disp_2k.png`. Potřebuje BaseColor / Albedo / Diffuse, další mapy jsou volitelné. Barvu načte jako sRGB, datové mapy jako Non-Color. Z kombinovaných ARM/ORM souborů kanály nerozděluje. Pro takovou sadu použij již sestavený Blender materiál. Ukázkové názvy označují typy map. Fotografie ani placené assety nejsou součástí ZIPu.



- **Box / height** promítá barvu, drsnost a výšku ze tří směrů v souřadnicích objektu. To je vhodné pro strmé stěny, kde by se horní UV projekce natahovala. Výšková mapa vede do výstupu Displacement. Volbou **Tile size** nastav velikost opakování v lokálních metrech. Pro začátek vyzkoušej 2 m na skále a 0,6 m u drobného štěrku, pak dolaď podle měřítka konkrétního skenu.

- **UV / Normal GL** pracuje s UVMap a tečnou OpenGL normálou. Základní počet opakování vychází z rozměrů terénu při importu. Dodatečně jej ovlivňuje i **UV Scale X/Y**. Mapy Normal DirectX vyžadují převod na OpenGL. Pokud je dodáš jako jedinou normálovou mapu, import je vynechá.

- **Automatic** vybere Box při dostupné výškové mapě, UV při samostatné Normal GL a Box pro samotnou barvu. Je-li vybraná současně výška i normála, automatický Box používá pro reliéf výšku. Obě mapy současně využije explicitní režim UV.

- Složený shader převezme **Surface** a připojený **Displacement** ze zdrojového materiálu, přednostně z výstupu určeného pro Cycles. Sdílí obrázky a pro řízení souřadnic vytváří vlastní kopie vnořených skupin. Ohlásí vynechaný výstup Volume. U původních PBR sad z importéru 2.5 rozpozná zapojení Height → Bump a v pracovní kopii z něj vytvoří skutečný displacement. Samotná Normal GL ovlivňuje osvětlení. Pro vlastní fyzický reliéf přiřaď výškovou mapu. Animované uzly na nejvyšší úrovni materiálu vyžadují statický zdroj nebo přesun animace do shaderové skupiny. Po úpravě zdrojového materiálu stiskni **Apply Texture Layers**.

- Bez vybraného materiálu dostanou čtyři základní vrstvy procedurální povrch. Nevyplněné **Highlands** používá podklad Ground. Pro přenos obrazových textur do jiného počítače ulož projekt s **File → External Data → Pack Resources**, případně přenes s projektem i soubory obrázků.



### Přehled skupin a nastavení



| Skupina ve Vertex-Group | Umístění a ovládání |

| --- | --- |

| `GeoScatter_Grass` | Původní maska trávy. Hranici u vody určuje Grass Shore Fade. |

| `GeoScatter_Shore_Stones` | Původní suchý pás. Stone Band Width a Stone Band Fade řídí jeho vodorovnou šířku a okraj. |

| `GeoScatter_Rock_Slopes` | Suché svahy. Rock Slope Start je počáteční úhel od vodorovné plochy. Rock Slope Fade je úhlová šířka přechodu. Výchozí 24° + 18° dává plnou váhu od 42°. |

| `GeoScatter_Lowlands` | Nízký suchý terén s vlastní horní hranicí a měkkým přechodem. Můžeš ho omezit také odspodu a podle sklonu. |

| `GeoScatter_Highlands` | Vyšší suchá místa. Highland Start je lokální Z v metrech vůči počátku objektu a Highland Fade je výška přechodu. |

| `GeoScatter_Beach` | Suchý břeh. Beach Width je vodorovný dosah od nejbližšího zatopeného vrcholu a Beach Rise omezuje převýšení nad hladinou. |

| `GeoScatter_Shallow_Water` | Zatopený terén blízko hladiny. Váha směrem do hloubky klesá k nule u Shallow Depth. |

| `GeoScatter_Water_Transition` | Spojitý pás po obou stranách čáry vody, včetně protínajících se polygonů. Ovládají jej Beach Width, Beach Rise a Shallow Depth. |

| `GeoScatter_Submerged` | Celé ponořené dno uvnitř skutečného obdélníku vody, včetně hlubších částí. |



Všechny skupiny mají na samotné vodní ploše nulovou váhu. Jednostranné skupiny při zapnuté vodě vynechávají úzké okolí polygonů protínajících hladinu, aby interpolace neposlala středy instancí na druhou stranu. Na hrubé mřížce může velmi úzká mělčina nebo pláž zmizet. V tom případě zvyš **Vertices X/Y**, rozšiř pás nebo použij oboustrannou skupinu. Při vypnutí **Show Water** pobřežní a podvodní skupiny vracejí nulu. Výškové masky i masky sklonu fungují také na suchém terénu.



**Schéma uzlů.** Grid s UVMap → posun terénu a erozní detail → finální Z a normála. Z nich se odvozují výšková pásma a sklon. Větev vody přidává rozdíl výšky vůči hladině, hranice obdélníku vody a vzdálenost od zatopených bodů v XY. Store Named Attribute uloží váhy na terén před spojením s vodou. Shader nad podkladem Ground postupně přimíchá volitelnou vrstvu Highlands, Rock, Underwater bed a nakonec Beach přes oboustranný pás. **Create Mesh Copy** převádí všech devět masek do skutečných vertex groups a zachovává potřebné atributy pro identický shader na kopii.



Procedurální rozšíření pro hory, kopce, ostrovy, pouštní duny, skalní útvary a sci-fi krajiny. Geometrie běží v Geometry Nodes, materiály jsou sestavené z uzlů a nastavení je uloženo v `.blend` souboru. Žádné stahování, textury ani další Python balíčky nejsou zapotřebí.



## Instalace a aktualizace



V Blenderu 5.3 otevři **Edit → Preferences → Get Extensions**, v nabídce vpravo nahoře zvol **Install from Disk** a vyber tento ZIP. Rozšíření případně zapni v **Preferences → Add-ons**. Starší verze tohoto doplňku používá stejný identifikátor: při instalaci ji Blender aktualizuje. Před aktualizací si ulož zálohu důležitých `.blend` souborů.



Terény ze starších verzí si po aktualizaci ponechají původní skupinu uzlů. Pro doplnění velikosti vody a nových dun označ starý terén a v panelu stiskni **Upgrade Terrain for Painted Layers**. Aktualizace zachová shodné parametry a přiřazený povrchový i vodní materiál. Starý tvar dun zůstane po převodu zachovaný; pro nový vzhled potom vyber **Dunes → Apply** nebo zvyš **Dune Realism**. Použití presetu přenastaví parametry tvaru a přiřadí výchozí pískový materiál. Při přechodu z verze 1.0 se kvůli změně generování ve verzi 2.0 může změnit tvar; původní vzhled zachováš, když převod nepoužiješ, nebo pracuj na kopii souboru.



## Základní postup



1. V 3D Viewportu stiskni **N → Terrain**. V **New style** vyber Realistic, Desert nebo Sci-fi a klikni na **Generate Terrain**. Objekt vznikne na pozici 3D kurzoru. Případně zvol **Add → Mesh → Terrain Styles**.

2. Označený terén má v panelu tři tlačítka pro okamžitou změnu stylu. Rozevírací seznam a **Apply** používají presety **Mountains, Hills, Islands, Dunes, Mesas, Plateaus, Craters**. Preset nastaví tvar i materiál; zachová uživatelské rozměry a rozlišení.

3. Tvar lze měnit v sekcích **Shape**, **Noise** a **Adjustments**. Jsou to přímé vstupy Geometry Nodes modifikátoru. Pro viditelné materiály použij **Material Preview** nebo **Rendered**.

4. **Randomize Seed** vygeneruje jinou variantu bez resetu zbylého nastavení. **Reset to Style Defaults** vrátí výchozí hodnoty právě zvoleného stylu a nový výchozí materiál, ponechá ale rozměry a rozlišení.

5. **Create Mesh Copy** vytvoří nový samostatný mesh z vyhodnocené geometrie, včetně případné hladiny. Původní procedurální objekt zůstane zachován. Upravená kopie již nereaguje na nastavení generátoru.



## Důležité ovladače



- **Size X / Size Y**: rozměry, výchozí hodnota 30 × 30 Blender jednotek. Jedna jednotka je jeden metr při Unit Scale 1. Při jiné Object Scale se výsledek dále transformuje.

- **Vertices X / Y**: rozlišení podkladu; 180 × 180 představuje 32 400 vrcholů. Vyšší hodnoty zlepšují reliéf, ale zpomalují viewport a spotřebovávají paměť.

- **Seed**, **Scale**, **Height**, **Detail**, **Roughness**, **Lacunarity**: varianta, frekvence útvarů, síla výšky a parametry fBm šumu. Vyšší Scale znamená drobnější tvary.

- **Warp**: nepravidelné zakřivení souřadnic šumu, 0 vypne jeho vliv. **Ridges** přimíchává hřebeny, **Style Intensity** upravuje převažující charakter stylu.

- **Wind Direction**: směr pouštních dun; projevuje se ve stylu Desert. **Island** zapíná postupný útlum k okraji; **Coast Irregularity** mění nepravidelnost jeho obrysu.

- **Dune Realism** přimíchává nový tvar dun; preset Dunes jej nastaví na 1. **Dune Bend** mění zakřivení hřebenů, **Dune Asymmetry** poměr pozvolného a strmého svahu a **Dune Sharpness** jejich tvar. Jemné zvlnění je součástí pískového shaderu a sílu lze upravit pomocí **Material → Sand ripples**. Jde o procedurální přiblížení, nikoli fyzikální simulaci větru.

- **Terraces / Terrace Step**: síla a velikost výškových stupňů. **Erosion Detail** přidává detail podle sklonu; je to vizuální aproximace, ne fyzikální simulace eroze. **Smooth** vyhlazuje pole výšky a potlačuje jemný detail.

- **Clamp Min / Max** omezují hlavní výšku; detail se přidává později a může limit lehce překročit. **Offset** posouvá výšku terénu v jeho lokálních souřadnicích.



## Materiál a voda



V sekci **Material** můžeš vybrat vlastní materiál ze seznamu nebo jej přiřadit přes běžný materiálový slot v **Material Properties**. Materiál musí být načtený v aktuálním `.blend` souboru; materiál z jiné knihovny do něj nejdřív přidej. Přiřazený materiál může používat vlastní uzly, obrazové textury i procedurální textury. Pokud je aktivních více slotů, povrch terénu používá materiál v právě aktivním slotu. Výběr materiálu je propisován do Geometry Nodes v závislosti na aktualizaci scény.



Nový terén poskytuje UV mapu `UVMap`, vytvořenou pro obdélníkovou mřížku. Velikost opakování textury lze nastavovat přes **Texture Mapping → UV Scale X / Y**. Na starších terénech je potřeba použít výše popsaný **Upgrade Terrain for Painted Layers**. UV mapa se přenáší i do kopie vytvořené tlačítkem **Create Mesh Copy**. U materiálu, který výslovně vyžaduje jinou pojmenovanou UV mapu nebo další externí textury, je potřeba odpovídajícím způsobem upravit jeho uzly nebo doplnit chybějící soubory.



U dodaných procedurálních materiálů lze v sekci **Material** měnit také barevný přechod výškových pásem, rozsah výšek (**Band min / max**), vliv sklonu a sílu detailu povrchu. Výchozí rozsah je přizpůsoben konkrétnímu presetu, takže při velké změně výšky jej lze ručně doladit. Sci-fi materiál dále nabízí hustotu šestiúhelníkové sítě, práh šířky linky a sílu emise.



V sekci **Water** zapni **Show Water** a nastav **Water Level**. Hladina je samostatný čtyřúhelník generovaný společně s terénem uvnitř Geometry Nodes, s vlastním vodním materiálem. **Water Scale X / Y** upravují rozměry vody jako násobek rozměrů terénu: 1 znamená stejný rozměr, 2 dvojnásobek a 0,5 polovinu. Střed hladiny zůstává uprostřed terénu. Preset **Islands** vodu zapíná automaticky. Její barvu a drsnost najdeš v **Material → Water surface**.



Pro průhlednou vodu použij Cycles, vhodné osvětlení a okolí k odrazu; u Eevee závisí zobrazení lomu na jeho nastavení. Jde o statickou hladinu, nikoli simulaci tekutiny, a materiál není automaticky závislý na hloubce vody. Voda nemá automaticky vytvořené dno ani objem.



## Tráva v Geo-Scatteru



Nový terén vytvoří skupinu **GeoScatter_Grass** a na vyhodnocovaném povrchu současně generuje stejnojmenný váhový atribut. V Geo-Scatteru vyber terén jako povrch pro rozptyl, v nastavení příslušné trávy zapni masku **Vertex-Group** a jako skupinu vyber nebo zadej `GeoScatter_Grass`. Nepoužívej přepnutí **Reverse**, protože by oblasti prohodilo.



Pokud je zapnutá **Show Water**, maska zakáže trávu pod **Water Level** v půdorysu vodní plochy a také na přilehlých polygonech. Nízký terén mimo zmenšenou vodní plochu zůstává suchý. **Grass Shore Fade** nastavuje šířku přechodu směrem do sucha. Maska reaguje na tvar, výšku i velikost vody. Při vypnuté vodě i skalním výchozu, prázdné Road Curve a vypnutém omezení na nížiny dostane celý terén váhu 1.



Dokud je terén procedurální, váhy jsou generované atributem modifikátoru; základní mesh sám o sobě neobsahuje vyhodnocené vrcholy. Chceš-li váhy upravovat ve Weight Paint nebo používat nástroje, které očekávají klasické váhy meshe, použij **Create Mesh Copy**. Kopie obsahuje skutečnou skupinu vrcholů se zapečenými váhami (s přesností na 1/1024). Ta už se po změně původní hladiny automaticky neaktualizuje.



## Kameny podél vody



Pro kameny je připravená druhá, samostatná skupina **GeoScatter_Shore_Stones**. V Geo-Scatteru ji nastav jako **Vertex-Group** masku systému, který rozmisťuje kameny. Trávě ponech původní masku `GeoScatter_Grass`. Nepoužívej Reverse, pokud nechceš výběr obrátit. Samotný doplněk žádné kameny nevytváří; ty vybereš v Geo-Scatteru.



V panelu **Geo-Scatter Vertex Groups → Dry shoreline stones** ovládáš **Width (m)** (šířka pásu od vody směrem do sucha) a **Fade (m)** (změkčení vnějšího okraje). Vzdálenost je přibližná vodorovná vzdálenost v lokálních jednotkách objektu, odvozená z nejbližšího zatopeného vrcholu mřížky. Přesnost proto závisí na rozlišení terénu; velmi úzký pás u hrubé mřížky nemusí obsahovat žádné body. Maska reaguje na změny hladiny a tvaru terénu. Když je voda vypnutá nebo terén nemá zatopené vrcholy, pás je prázdný. Středy instancí se neumisťují na zatopené části, velký kámen ale může svým okrajem do vody zasahovat.



Také tuto masku vytváří Geometry Nodes jako živý atribut a nabízí ji ve výběru skupin Geo-Scatteru. **Create Mesh Copy** uloží obě masky jako klasické vertex groups; v kopii jsou statické a pozdější změny procedurálního terénu je již neovlivní.



Každý nově vytvořený terén má vlastní skupinu uzlů a vlastní materiály. Výška a sklon se ukládají jako `tsg_height` a `tsg_slope`. Použití stylu/presetu nahrazuje povrchový materiál; pokud máš vlastní, ulož si jej předem a znovu jej přiřaď. Upravit styl nebo preset znamená přenastavit tvarové hodnoty daného objektu.



## Práce se zdrojem a další možnosti



Pro vlastní instalovatelný ZIP vlož `blender_manifest.toml`, všechny soubory `.py` a licenci přímo do kořene archivu. Přiložený `Zdrojovy_Kod.md` obsahuje manifest i každý zdrojový soubor ve vlastním bloku.



Pro texturu skalního výchozu a vlhkého břehu lze použít například tyto fotografické sady pod CC0. [Coast Land Rocks 01](https://polyhaven.com/a/coast_land_rocks_01) · [Coast Sand 01](https://polyhaven.com/a/coast_sand_01)



Pro vlastní rozptyl v Geometry Nodes načti vybranou masku přes **Named Attribute → Float**, vynásob jí hustotu **Distribute Points on Faces** a připoj **Instance on Points**. Pro export výškové mapy lze na samostatné kopii převést `tsg_height` na rozsah 0–1 a vypéct emisi do float EXR přes UVMap. Pro vzdálený záběr vytvoř kopii procedurálního terénu s nižšími **Vertices X/Y**. Zkontroluj přitom úzké pobřežní pásy, jejichž přesnost závisí na hustotě vrcholů.



## Obsah a licence



`nodes_builder.py` staví Geometry Nodes, `materials.py` shadery, `presets.py` hodnoty, `operators.py` příkazy, `ui.py` panel a nabídku a `__init__.py` registraci. Kompletní kód je též v souboru `Zdrojovy_Kod.md` v archivu. Licence GPL-3.0-or-later. Žádné nody ani materiály nejsou náhradou za simulaci přírodní eroze, vody nebo větru.

