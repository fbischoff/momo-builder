// Prueffaelle fuer den Molekuelbaukasten.
//
// Diese Datei wird von test/testlauf.py in eine Kopie der index.html eingesetzt
// und in Chrome ausgefuehrt. DATEIEN wird dabei vom Skript erzeugt und enthaelt
// echte XYZ-Dateien aus lehre/ - der Parser soll an den Dialekten scheitern
// duerfen, bevor es Studierende tun.
var aus = [];
function sag(s) { aus.push(s); }
function pruef(name, ok, info) { sag((ok ? "OK   " : "FEHL ") + name + "   " + (info || "")); }

// Ein geworfener Fehler in einem Block darf nicht die ganze Ausgabe
// verschlucken - sonst steht am Ende nur "die Seite hat einen Fehler geworfen"
// und man weiss nicht einmal, welcher Block es war.
function block(name, fn) {
    try { fn(); }
    catch (e) {
        pruef(name + " (Ausnahme)", false,
              e.message + " | " + String(e.stack || "").split("\n")[1]);
    }
}
var M = window.molbau;

// ---- 1. XYZ-Dialekte ----
try {
    M.laden(DATEIEN.h2o_dimer);
    pruef("XYZ Standard (h2o_dimer)", M.molekuel().atome.length === 6,
          M.molekuel().atome.length + " Atome, " + M.molekuel().bindungen.length + " Bindungen");
} catch (e) { pruef("XYZ Standard", false, e.message); }

try {
    M.laden(DATEIEN.s1);
    var a = M.molekuel().atome;
    pruef("XYZ kleingeschrieben + 4. Spalte (s1)",
          a.length === 7 && a[0].el === 13 && a[2].el === 8,
          a.length + " Atome, erstes = Z" + a[0].el);
} catch (e) { pruef("XYZ kleingeschrieben", false, e.message); }

try {
    M.laden(DATEIEN.ethan);
    var b = M.molekuel().atome;
    pruef("XYZ eingerueckt + negative 4. Spalte (ethan)",
          b.length === 8 && b[0].el === 6, b.length + " Atome, " +
          M.molekuel().bindungen.length + " Bindungen erkannt");
} catch (e) { pruef("XYZ eingerueckt", false, e.message); }

try {
    M.laden(DATEIEN.final);
    pruef("XYZ Kommentar ohne Wert (final)", M.molekuel().atome.length === 6,
          M.molekuel().atome.length + " Atome");
} catch (e) { pruef("XYZ Kommentar ohne Wert", false, e.message); }

// ---- 2. Gradientenpruefung ----
["benzol", "ethanol", "methan"].forEach(function (name) {
    M.beispiel(name);
    // Absichtlich verzerren: an einer entspannten Geometrie ist der Gradient
    // fast null und die Pruefung damit nichtssagend.
    M.molekuel().atome.forEach(function (a, i) {
        a.x += 0.13 * Math.sin(i * 1.7); a.y += 0.11 * Math.cos(i * 2.3); a.z += 0.09 * Math.sin(i * 3.1);
    });
    var abw = M.pruefeGradient();
    pruef("Gradient " + name + " (verzerrt)", abw < 1e-5, "Abweichung " + abw.toExponential(2));
});

// ---- 3. Wasser ----
M.beispiel("wasser");
M.optimiere();
var A = M.molekuel().atome;
pruef("Wasser: H-Autofill", A.length === 3, A.length + " Atome");
if (A.length === 3) {
    var w = M.messen(1, 0, 2), d = M.messen(0, 1);
    pruef("Wasser: Winkel H-O-H", w > 100 && w < 112, w.toFixed(1) + " Grad");
    pruef("Wasser: Abstand O-H",  d > 0.90 && d < 1.10, d.toFixed(3) + " A");
}

// ---- 4. Methan ----
M.beispiel("methan");
M.optimiere();
A = M.molekuel().atome;
pruef("Methan: H-Autofill", A.length === 5, A.length + " Atome");
if (A.length === 5) {
    var winkel = [], schlecht = 0;
    for (var i = 1; i <= 4; i++) for (var j = i + 1; j <= 4; j++) {
        var wi = M.messen(i, 0, j);
        winkel.push(wi);
        if (Math.abs(wi - 109.47) > 2.0) schlecht++;
    }
    var mi = Math.min.apply(null, winkel), ma = Math.max.apply(null, winkel);
    pruef("Methan: alle H-C-H tetraedrisch", schlecht === 0,
          "Bereich " + mi.toFixed(1) + " bis " + ma.toFixed(1) + " Grad");
    var dch = M.messen(0, 1);
    pruef("Methan: C-H Abstand", dch > 1.00 && dch < 1.20, dch.toFixed(3) + " A");
}

// ---- 5. Benzol ----
M.beispiel("benzol");
var rb = M.optimiere();
A = M.molekuel().atome;
pruef("Benzol: Atomzahl", A.length === 12, A.length + " Atome");
if (A.length === 12) {
    var mx=0,my=0,mz=0;
    A.forEach(function(p){mx+=p.x;my+=p.y;mz+=p.z;});
    mx/=A.length; my/=A.length; mz/=A.length;
    function vv(p){return [p.x-mx,p.y-my,p.z-mz];}
    var p0=vv(A[0]), p1=vv(A[2]), n=[
        p0[1]*p1[2]-p0[2]*p1[1], p0[2]*p1[0]-p0[0]*p1[2], p0[0]*p1[1]-p0[1]*p1[0]];
    var ln=Math.sqrt(n[0]*n[0]+n[1]*n[1]+n[2]*n[2]);
    var maxAb=0;
    A.forEach(function(p){var q=vv(p);
        var dd=Math.abs((q[0]*n[0]+q[1]*n[1]+q[2]*n[2])/ln); if(dd>maxAb)maxAb=dd;});
    pruef("Benzol: planar", maxAb < 0.05, "groesste Abweichung " + maxAb.toFixed(4) + " A");
    var cc = [];
    for (var k = 0; k < 6; k++) cc.push(M.messen(k, (k + 1) % 6));
    var cmin = Math.min.apply(null, cc), cmax = Math.max.apply(null, cc);
    pruef("Benzol: C-C Abstaende", cmin > 1.30 && cmax < 1.50,
          cmin.toFixed(3) + " bis " + cmax.toFixed(3) + " A");
    pruef("Benzol: konvergiert", rb.konvergiert,
          rb.schritte + " Schritte, |F|max " + rb.maxKraft.toFixed(4));
}

// ---- 6. Ethan ----
M.laden("2\n\nC 0 0 0\nC 1.6 0 0\n");
M.absaettigen();
M.optimiere();
A = M.molekuel().atome;
pruef("Ethan: 8 Atome nach Absaettigung", A.length === 8, A.length + " Atome");
if (A.length === 8) {
    var dcc = M.messen(0, 1);
    pruef("Ethan: C-C Abstand", dcc > 1.45 && dcc < 1.62, dcc.toFixed(3) + " A");
    var t = Math.abs(M.messen(2, 0, 1, 5));
    var gestaffelt = Math.abs(t - 60) < 20 || Math.abs(t - 180) < 20;
    pruef("Ethan: gestaffelt", gestaffelt, "Diederwinkel " + t.toFixed(1) + " Grad");
}


// ---- Mehrfachbindungen ----
[["Ethen","C 0 0 0\nC 1.4 0 0\n",2,1.30,1.38],
 ["Ethin","C 0 0 0\nC 1.25 0 0\n",3,1.15,1.25]].forEach(function (fall) {
    M.laden("2\n\n" + fall[1]);
    M.molekuel().bindungen[0].ordnung = fall[2];
    M.absaettigen(); M.optimiere();
    var d = M.messen(0, 1);
    pruef(fall[0] + ": C-C Abstand", d > fall[3] && d < fall[4], d.toFixed(3) + " A");
});

// ---- Export: XYZ ----
M.beispiel("wasser");

var xyz = M.xyz();
pruef("XYZ-Export Kopfzeile", xyz.split("\n")[0].trim() === "3", "'" + xyz.split("\n")[0] + "'");


// ---- Bedienung: der Zustandsautomat des Zeichenwerkzeugs ----
// Bis hierher wurde nur die Chemie geprueft. Die Maussteuerung ist aber die
// Stelle, an der sich ein Editor kaputt anfuehlt, wenn ein Uebergang fehlt.
(function () {
    var leinwand = M._leinwand();
    var r = leinwand.getBoundingClientRect();

    function zeiger(art, x, y, zusatz) {
        var e = new PointerEvent(art, Object.assign({
            clientX: x, clientY: y, pointerId: 1, bubbles: true, button: 0
        }, zusatz || {}));
        leinwand.dispatchEvent(e);
    }
    function klick(x, y) { zeiger("pointerdown", x, y); zeiger("pointerup", x, y); }
    function ziehen(x0, y0, x1, y1) {
        zeiger("pointerdown", x0, y0);
        zeiger("pointermove", (x0 + x1) / 2, (y0 + y1) / 2);
        zeiger("pointermove", x1, y1);
        zeiger("pointerup", x1, y1);
    }

    // Leeren Zustand herstellen
    document.getElementById("btnLeeren").click();
    document.getElementById("wkzZeichnen").click();
    document.getElementById("autoH").checked = false;

    var mx = r.left + r.width / 2, my = r.top + r.height / 2;

    klick(mx, my);
    pruef("Klick ins Leere setzt ein Atom", M.molekuel().atome.length === 1,
          M.molekuel().atome.length + " Atome");

    // Ziehen im Leeren dreht nur die Ansicht, es darf nichts entstehen
    var vorher = M.molekuel().atome.length;
    ziehen(mx - 150, my - 100, mx - 40, my + 60);
    pruef("Ziehen im Leeren setzt kein Atom", M.molekuel().atome.length === vorher,
          M.molekuel().atome.length + " Atome");

    // Von einem Atom ins Leere ziehen: neues Atom, gleich gebunden
    var p0 = M._schirm(0);
    ziehen(p0.x, p0.y, p0.x + 110, p0.y - 70);
    pruef("Ziehen vom Atom ins Leere bindet",
          M.molekuel().atome.length === 2 && M.molekuel().bindungen.length === 1,
          M.molekuel().atome.length + " Atome, " + M.molekuel().bindungen.length + " Bindungen");

    if (M.molekuel().bindungen.length === 1) {
        var d = M.messen(0, 1);
        pruef("neue Bindung hat sinnvolle Laenge", d > 1.2 && d < 1.8, d.toFixed(3) + " A");

        // Von Atom zu Atom ziehen, wenn die Bindung schon da ist: Ordnung hoch
        var a0 = M._schirm(0), a1 = M._schirm(1);
        ziehen(a0.x, a0.y, a1.x, a1.y);
        pruef("erneutes Ziehen erhoeht die Ordnung",
              M.molekuel().bindungen[0].ordnung === 2 &&
              M.molekuel().atome.length === 2,
              "Ordnung " + M.molekuel().bindungen[0].ordnung +
              ", " + M.molekuel().atome.length + " Atome");
    }

    // Tastatur: Elementsymbol waehlen
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "o", bubbles: true }));
    klick(mx + 180, my + 120);
    var letzt = M.molekuel().atome[M.molekuel().atome.length - 1];
    pruef("Tippen von 'o' waehlt Sauerstoff", letzt.el === 8, "Z = " + letzt.el);

    // Undo
    var n1 = M.molekuel().atome.length;
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "z", ctrlKey: true, bubbles: true }));
    pruef("Strg+Z nimmt das letzte Atom zurueck", M.molekuel().atome.length === n1 - 1,
          n1 + " -> " + M.molekuel().atome.length + " Atome");

    document.getElementById("autoH").checked = true;
})();

// ---- Rechtsklick loescht, Linksklick tauscht das Element ----
(function () {
    var leinwand = M._leinwand();
    var r = leinwand.getBoundingClientRect();
    var mx = r.left + r.width / 2, my = r.top + r.height / 2;

    function zeiger(art, x, y, taste) {
        leinwand.dispatchEvent(new PointerEvent(art, {
            clientX: x, clientY: y, pointerId: 1, bubbles: true, button: taste || 0
        }));
    }
    function klick(x, y, taste) { zeiger("pointerdown", x, y, taste); zeiger("pointerup", x, y, taste); }
    function ziehen(x0, y0, x1, y1, taste) {
        zeiger("pointerdown", x0, y0, taste);
        zeiger("pointermove", (x0+x1)/2, (y0+y1)/2, taste);
        zeiger("pointermove", x1, y1, taste);
        zeiger("pointerup", x1, y1, taste);
    }
    function leeren() { document.getElementById("btnLeeren").click(); }
    function anzahl() { return M.molekuel().atome.length; }

    function waehle(sym) {
        window.dispatchEvent(new KeyboardEvent("keydown", { key: sym, bubbles: true }));
    }

    document.getElementById("wkzZeichnen").click();
    document.getElementById("autoH").checked = false;
    // Der vorige Block hat Sauerstoff stehen lassen. Das gewaehlte Element ist
    // hier Teil der Voraussetzung, also ausdruecklich setzen statt erben.
    waehle("c");

    // Rechtsklick auf ein Atom loescht es
    leeren();
    klick(mx, my);
    var p0 = M._schirm(0);
    klick(p0.x, p0.y, 2);
    pruef("Rechtsklick auf Atom loescht", anzahl() === 0, anzahl() + " Atome");

    // Rechtsklick ins Leere darf nichts anfassen
    klick(mx, my);
    klick(mx + 220, my + 160, 2);
    pruef("Rechtsklick ins Leere loescht nichts", anzahl() === 1, anzahl() + " Atome");

    // Mit rechts ziehen dreht die Ansicht, es darf nicht geloescht werden
    var p1 = M._schirm(0);
    ziehen(p1.x, p1.y, p1.x + 120, p1.y + 80, 2);
    pruef("Ziehen mit rechts loescht nicht", anzahl() === 1, anzahl() + " Atome");

    // Rechtsklick auf eine Bindung loescht die Bindung, nicht die Atome
    leeren();
    M.laden("2\n\nC 0 0 0\nC 1.54 0 0\n");
    var mitte = M._schirm(0), zweit = M._schirm(1);
    klick((mitte.x + zweit.x) / 2, (mitte.y + zweit.y) / 2, 2);
    pruef("Rechtsklick auf Bindung loescht nur die Bindung",
          anzahl() === 2 && M.molekuel().bindungen.length === 0,
          anzahl() + " Atome, " + M.molekuel().bindungen.length + " Bindungen");

    // Geloeschte Atome nehmen ihre Wasserstoffe mit
    leeren();
    waehle("c");
    document.getElementById("autoH").checked = true;
    klick(mx, my);                                   // Kohlenstoff -> CH4
    var vorCH4 = anzahl();
    document.getElementById("autoH").checked = false; // sonst waechst gleich neues nach
    var pc = M._schirm(0);
    klick(pc.x, pc.y, 2);
    pruef("Loeschen nimmt die Wasserstoffe mit (CH4 -> nichts)",
          vorCH4 === 5 && anzahl() === 0,
          "CH4 hatte " + vorCH4 + " Atome, uebrig " + anzahl());

    // Beim Ethan darf nur die eine Methylgruppe verschwinden
    leeren();
    document.getElementById("autoH").checked = true;
    M.laden("2\n\nC 0 0 0\nC 1.54 0 0\n");
    M.absaettigen();
    var vorEthan = anzahl();
    document.getElementById("autoH").checked = false;
    var pe = M._schirm(0);
    klick(pe.x, pe.y, 2);
    var rest = M.molekuel().atome;
    var schwer = rest.filter(function (a) { return a.el !== 1; }).length;
    pruef("Ethan minus ein C laesst genau eine Methylgruppe",
          vorEthan === 8 && rest.length === 4 && schwer === 1,
          "aus " + vorEthan + " Atomen wurden " + rest.length + " (" + schwer + " Schweratom)");

    // Ein H, das noch woanders haengt, bleibt stehen; ein geloeschtes H reisst
    // nichts mit sich.
    leeren();
    waehle("c");
    document.getElementById("autoH").checked = true;
    klick(mx, my);
    var ph = M._schirm(1);                           // eines der vier H
    document.getElementById("autoH").checked = false;
    klick(ph.x, ph.y, 2);
    pruef("Loeschen eines H entfernt nur dieses H", anzahl() === 4, anzahl() + " Atome");

    // Linksklick tauscht das Element - mit Wasserstoffnachfuehrung
    document.getElementById("autoH").checked = true;
    leeren();
    waehle("c");
    klick(mx, my);                                   // Kohlenstoff -> CH4
    var nachC = anzahl();
    waehle("o");
    var pC = M._schirm(0);
    klick(pC.x, pC.y);                               // daraus wird Sauerstoff
    var A = M.molekuel().atome;
    pruef("Klick auf Atom tauscht Element (CH4 -> H2O)",
          nachC === 5 && A.length === 3 && A[0].el === 8,
          "CH4 hatte " + nachC + " Atome, jetzt " + A.length + " mit Z" + A[0].el);

    // Beim Tausch muessen die Bindungen zu Schweratomen stehen bleiben
    document.getElementById("autoH").checked = false;
    leeren();
    M.laden("2\n\nC 0 0 0\nC 1.54 0 0\n");
    waehle("n");
    var q0 = M._schirm(0);
    klick(q0.x, q0.y);
    pruef("Tausch erhaelt die Bindung",
          M.molekuel().atome[0].el === 7 && M.molekuel().bindungen.length === 1,
          "Z" + M.molekuel().atome[0].el + ", " + M.molekuel().bindungen.length + " Bindung(en)");

    // Gleiches Element angeklickt: nur auswaehlen, kein Undo-Schritt
    var tiefeVorher = M.molekuel().atome[0].el;
    klick(q0.x, q0.y);
    pruef("Klick auf gleiches Element aendert nichts",
          M.molekuel().atome[0].el === tiefeVorher && M.molekuel().atome.length === 2,
          "Z" + M.molekuel().atome[0].el + ", " + M.molekuel().atome.length + " Atome");

    // "c", klicken, "o" muss Sauerstoff geben und nicht Cobalt: der Puffer fuer
    // getippte Symbole darf einen Klick nicht ueberleben.
    leeren();
    document.getElementById("autoH").checked = false;
    waehle("c");
    klick(mx, my);
    waehle("o");
    klick(mx + 150, my + 90);
    var letzte = M.molekuel().atome[M.molekuel().atome.length - 1];
    pruef("Tippuffer endet beim Klicken (c, Klick, o = Sauerstoff)",
          letzte.el === 8, "Z" + letzte.el);

    leeren();
    document.getElementById("autoH").checked = true;
    waehle("c");
})();

// ---- Innere Koordinaten ----
(function () {
    // An einer verzerrten Geometrie pruefen: an einer entspannten ist der
    // Gradient fast null und die Pruefung sagt nichts.
    M.beispiel("ethanol");
    M.molekuel().atome.forEach(function (a, i) {
        a.x += 0.17*Math.sin(i*1.7); a.y += 0.13*Math.cos(i*2.3); a.z += 0.11*Math.sin(i*3.1);
    });
    [["abstand", [0,1]], ["winkel", [2,0,1]], ["dieder", [2,0,1,3]]].forEach(function (f) {
        var abw = M.pruefeKoordGradient(f[0], f[1]);
        pruef("dq/dx " + f[0], abw < 1e-7, "Abweichung " + abw.toExponential(2));
    });

    // Werte gegen den zweiten, unabhaengigen Rechenweg in molbau.messen().
    var ids = M.molekuel().atome.slice(0, 4).map(function (a) { return a.id; });
    var kA = M.koord(ids.slice(0, 2)), kW = M.koord(ids.slice(0, 3)), kD = M.koord(ids);
    pruef("Abstand stimmt mit messen() ueberein",
          Math.abs(kA.anzeige - M.messen(0,1)) < 1e-9, kA.anzeige.toFixed(6));
    pruef("Winkel stimmt mit messen() ueberein",
          Math.abs(kW.anzeige - M.messen(0,1,2)) < 1e-8,
          kW.anzeige.toFixed(5) + " gegen " + M.messen(0,1,2).toFixed(5));
    // messen() erwartet i,j,k,l in derselben Reihenfolge wie die Koordinate
    pruef("Dieder stimmt mit messen() ueberein",
          Math.abs(M.innereKoordinate("dieder",[0,1,2,3],
              (function(){var x=[];M.molekuel().atome.forEach(function(a){x.push(a.x,a.y,a.z);});return x;})()
          ).wert * 180/Math.PI - M.messen(0,1,2,3)) < 1e-8,
          M.messen(0,1,2,3).toFixed(5));

    // Umwicklung: 179 und -179 Grad liegen 2 Grad auseinander, nicht 358.
    var d = M.innereKoordinate; // nur damit die Zeile kurz bleibt
    pruef("Diederdifferenz wickelt um",
          Math.abs(Math.atan2(Math.sin(179*Math.PI/180 - (-179*Math.PI/180)),
                              Math.cos(179*Math.PI/180 - (-179*Math.PI/180))) * 180/Math.PI + 2) < 1e-9,
          "+179 gegen -179 = -2 Grad");
})();

// ---- Fragmentzerlegung ----
(function () {
    M.laden("2\n\nC 0 0 0\nC 1.54 0 0\n");
    M.absaettigen();
    var A = M.molekuel().atome;
    var c1 = A[0].id, c2 = A[1].id;
    var f = M.fragment(c1, c2);
    pruef("Ethan teilt an der C-C-Bindung 4/4",
          f && f.length === 4, f ? f.length + " Atome jenseits" : "null");

    M.beispiel("benzol");
    var B = M.molekuel().atome.filter(function (a) { return a.el === 6; });
    var fr = M.fragment(B[0].id, B[1].id);
    pruef("Ringbindung im Benzol hat kein Fragment", fr === null,
          fr === null ? "null, richtig" : fr.length + " Atome - falsch");

    // Eine C-H-Bindung im Benzol ist dagegen zerlegbar: das H haengt allein
    var H = M.molekuel().atome.filter(function (a) { return a.el === 1; })[0];
    var nachbarC = M.molekuel().bindungen.filter(function (b) {
        return b.a === H.id || b.b === H.id; })[0];
    var cid = (nachbarC.a === H.id) ? nachbarC.b : nachbarC.a;
    var fh = M.fragment(cid, H.id);
    pruef("C-H im Benzol trennt genau ein H ab", fh && fh.length === 1,
          fh ? fh.length + " Atome" : "null");
})();

// ---- Groessen verstellen (starre Fragmentbewegung) ----
(function () {
    function ethan() {
        M.laden("2\n\nC 0 0 0\nC 1.54 0 0\n");
        M.absaettigen();
        M.optimiere();
        return M.molekuel().atome.map(function (a) { return a.id; });
    }
    function wert(ids) { return M.koord(ids).anzeige; }

    // Abstand
    var id = ethan();
    var r = M.setze([id[0], id[1]], 1.80);
    pruef("Abstand laesst sich setzen",
          r.ok && Math.abs(wert([id[0],id[1]]) - 1.80) < 1e-9,
          wert([id[0], id[1]]).toFixed(9));

    // Die Methylgruppe muss dabei starr geblieben sein: alle C-H-Abstaende
    // und H-C-H-Winkel der bewegten Seite unveraendert.
    id = ethan();
    var vorCH = [5,6,7].map(function (n) { return wert([id[1], id[n]]); });
    var vorHCH = wert([id[5], id[1], id[6]]);
    M.setze([id[0], id[1]], 2.10);
    var nachCH = [5,6,7].map(function (n) { return wert([id[1], id[n]]); });
    var starr = nachCH.every(function (d, n) { return Math.abs(d - vorCH[n]) < 1e-9; })
                && Math.abs(wert([id[5], id[1], id[6]]) - vorHCH) < 1e-8;
    pruef("bewegtes Fragment bleibt starr", starr,
          "C-H " + vorCH[0].toFixed(6) + " -> " + nachCH[0].toFixed(6));

    // Winkel
    id = ethan();
    r = M.setze([id[2], id[0], id[1]], 100.0);
    pruef("Winkel laesst sich setzen",
          r.ok && Math.abs(wert([id[2],id[0],id[1]]) - 100.0) < 1e-7,
          wert([id[2], id[0], id[1]]).toFixed(7));

    // Diederwinkel
    id = ethan();
    r = M.setze([id[2], id[0], id[1], id[5]], 45.0);
    pruef("Diederwinkel laesst sich setzen",
          r.ok && Math.abs(wert([id[2],id[0],id[1],id[5]]) - 45.0) < 1e-7,
          wert([id[2], id[0], id[1], id[5]]).toFixed(7));

    // ... auch ueber den Schnitt bei 180 Grad hinweg
    id = ethan();
    M.setze([id[2], id[0], id[1], id[5]], 170.0);
    M.setze([id[2], id[0], id[1], id[5]], -170.0);
    pruef("Diederwinkel auch ueber 180 Grad hinweg",
          Math.abs(wert([id[2],id[0],id[1],id[5]]) + 170.0) < 1e-7,
          wert([id[2], id[0], id[1], id[5]]).toFixed(7));

    // Im Ring darf nur das Endatom wandern, nicht der halbe Ring
    M.beispiel("benzol");
    var C = M.molekuel().atome.filter(function (a) { return a.el === 6; })
                              .map(function (a) { return a.id; });
    var vorher = M.molekuel().atome.length;
    var rr = M.setze([C[0], C[1]], 1.60);
    pruef("Ringbindung: nur das Endatom wandert",
          rr.ok && rr.ganz === false && M.molekuel().atome.length === vorher,
          rr.ganz === false ? "ganz=false, richtig gemeldet" : "ganz=" + rr.ganz);
})();

// ---- Zwangsbedingungen ----
(function () {
    function wert(ids) { return M.koord(ids).anzeige; }

    // (A) Der Projektor als reine Algebra, mit absichtlich geteilten Atomen:
    // Abstand C-C und Winkel H-C-C haben das C gemeinsam, ihre Gradienten sind
    // also nicht orthogonal. Einzeln nacheinander zu projizieren faellt hier durch.
    M.laden("2\n\nC 0 0 0\nC 1.54 0 0\n"); M.absaettigen(); M.optimiere();
    var id = M.molekuel().atome.map(function (a) { return a.id; });
    var pr = M._projProbe([
        { typ: "abstand", ids: [id[0], id[1]], wert: 1.54 },
        { typ: "winkel",  ids: [id[2], id[0], id[1]], wert: 110 },
        { typ: "dieder",  ids: [id[2], id[0], id[1], id[5]], wert: 60 }
    ]);
    pruef("Projektion laesst keinen Rest in Bedingungsrichtung", pr.rest < 1e-10,
          "Rest " + pr.rest.toExponential(2));
    pruef("Projektor ist idempotent", pr.idem < 1e-9, "P(Pg)-Pg = " + pr.idem.toExponential(2));
    pruef("Projektor ist symmetrisch", pr.sym < 1e-9, "Abweichung " + pr.sym.toExponential(2));

    // (B) Nullprobe: auf den Gleichgewichtswert zwingen darf nichts aendern.
    var FEIN = 1e-4;              // scharfe Konvergenz nur fuer die Pruefungen
    M.beispiel("wasser");
    var W = M.molekuel().atome.map(function (a) { return a.id; });
    var frei = M.zwangOptimiere([], 20000, FEIN);
    var thetaEq = wert([W[1], W[0], W[2]]), ohEq = wert([W[0], W[1]]);
    var eEq = frei.E;
    // Verglichen wird ueber innere Koordinaten, nicht ueber RMSD: das Molekuel
    // darf frei drehen und wandern, RMSD ohne Ueberlagerung bestrafte das.
    var r0 = M.zwangOptimiere([{ typ: "winkel", ids: [W[1], W[0], W[2]], wert: thetaEq }],
                              20000, FEIN);
    pruef("Zwang auf den Gleichgewichtswert aendert nichts",
          Math.abs(wert([W[1],W[0],W[2]]) - thetaEq) < 1e-5 &&
          Math.abs(wert([W[0],W[1]]) - ohEq) < 1e-5 &&
          Math.abs(r0.mult[0]) < 1e-3,
          "dTheta " + Math.abs(wert([W[1],W[0],W[2]])-thetaEq).toExponential(1) +
          ", dOH " + Math.abs(wert([W[0],W[1]])-ohEq).toExponential(1) +
          ", Multiplikator " + r0.mult[0].toExponential(2));

    // (C) Ausgelenkt: Winkel muss exakt sitzen, und beide O-H bleiben gleich.
    M.beispiel("wasser");
    var r5 = M.zwangOptimiere([{ typ: "winkel", ids: [W[1], W[0], W[2]], wert: thetaEq + 5 }],
                              20000, FEIN);
    var ist = wert([W[1], W[0], W[2]]);
    var oh1 = wert([W[0], W[1]]), oh2 = wert([W[0], W[2]]);
    pruef("Zwangswinkel wird exakt getroffen", Math.abs(ist - (thetaEq+5)) < 1e-6,
          ist.toFixed(8) + " statt " + (thetaEq+5).toFixed(8));
    pruef("Energie liegt ueber dem freien Minimum", r5.E > eEq,
          r5.E.toFixed(4) + " gegen " + eEq.toFixed(4));
    pruef("beide O-H bleiben gleich lang", Math.abs(oh1 - oh2) < 1e-6,
          oh1.toFixed(8) + " / " + oh2.toFixed(8));

    // (D) Zwei Bedingungen mit gemeinsamem Atom, gleichzeitig
    M.beispiel("wasser");
    var r2 = M.zwangOptimiere([
        { typ: "winkel",  ids: [W[1], W[0], W[2]], wert: 100.0 },
        { typ: "abstand", ids: [W[0], W[1]], wert: 1.05 }
    ], 20000, FEIN);
    pruef("zwei gekoppelte Bedingungen halten gleichzeitig",
          Math.abs(wert([W[1],W[0],W[2]]) - 100.0) < 1e-6 &&
          Math.abs(wert([W[0],W[1]]) - 1.05) < 1e-8,
          "Winkel " + wert([W[1],W[0],W[2]]).toFixed(7) +
          ", O-H " + wert([W[0],W[1]]).toFixed(8));

    // (E) Abstandszwang am Ethan, mit Konvergenz
    M.laden("2\n\nC 0 0 0\nC 1.54 0 0\n"); M.absaettigen(); M.optimiere();
    id = M.molekuel().atome.map(function (a) { return a.id; });
    var rc = M.zwangOptimiere([{ typ: "abstand", ids: [id[0], id[1]], wert: 1.70 }]);
    pruef("Abstandszwang konvergiert und sitzt",
          rc.konvergiert && Math.abs(wert([id[0],id[1]]) - 1.70) < 1e-8,
          "|F_t|max " + rc.maxKraft.toFixed(4) + ", r = " + wert([id[0],id[1]]).toFixed(8));
})();

// ---- Scan: die Rotationsbarriere des Ethans ----
// Die aussagekraeftigste Einzelpruefung des ganzen Programms. Sie trifft
// gleichzeitig Projektion, SHAKE, Vorzeichen des Torsionsgradienten und die
// Umwicklung bei 180 Grad - ein Fehler in irgendeinem davon verformt die Kurve
// sofort sichtbar.
(function () {
    var FEIN = 1e-4;
    M.laden("2\n\nC 0 0 0\nC 1.54 0 0\n");
    M.absaettigen();
    M.optimiere();
    var id = M.molekuel().atome.map(function (a) { return a.id; });
    var dieder = [id[2], id[0], id[1], id[5]];

    var N = 25;                                  // 0, 15, ... 360 Grad
    var sc = M.scan([{ typ: "dieder", ids: dieder, wert: 0 }], 0, 0, 360, N, FEIN);
    var E = sc.punkte.map(function (p) { return p.E; });

    pruef("Scan liefert alle Punkte",
          sc.punkte.length === N && sc.punkte.every(function (p) { return p.konvergiert; }),
          sc.punkte.length + " Punkte, " +
          sc.punkte.filter(function (p) { return p.konvergiert; }).length + " konvergiert");

    var trefferfehler = 0;
    sc.punkte.forEach(function (p) {
        var d = Math.atan2(Math.sin((p.ist-p.soll)*Math.PI/180),
                           Math.cos((p.ist-p.soll)*Math.PI/180)) * 180/Math.PI;
        trefferfehler = Math.max(trefferfehler, Math.abs(d));
    });
    pruef("jeder Punkt trifft seinen Sollwert", trefferfehler < 1e-6,
          "groesste Abweichung " + trefferfehler.toExponential(2) + " Grad");

    // Dreizaehligkeit: E(phi) = E(phi+120), also E[i] = E[i+8] bei 15-Grad-Schritten
    var f3 = 0;
    for (var i = 0; i + 8 < N; i++) f3 = Math.max(f3, Math.abs(E[i] - E[i+8]));
    // 2e-2 und nicht schaerfer: jeder Punkt konvergiert nur bis |F_t| < 1e-4,
    // und Punkt i und i+8 werden ueber verschiedene Wege erreicht. Eine wirklich
    // nicht dreizaehlige Kurve waeche um die Groessenordnung der Barriere ab.
    pruef("Kurve ist dreizaehlig", f3 < 2e-2, "groesste Abweichung " + f3.toExponential(2) + " kcal/mol");

    // Spiegelsymmetrie: E(phi) = E(-phi), also E[i] = E[N-1-i]
    var fs = 0;
    for (i = 0; i < N; i++) fs = Math.max(fs, Math.abs(E[i] - E[N-1-i]));
    pruef("Kurve ist spiegelsymmetrisch", fs < 1e-3, "groesste Abweichung " + fs.toExponential(2));

    // Lage der Extrema: Minima gestaffelt (60/180/300), Maxima ekliptisch (0/120/240)
    var iMin = E.indexOf(Math.min.apply(null, E));
    var iMax = E.indexOf(Math.max.apply(null, E));
    var gradMin = sc.punkte[iMin].soll, gradMax = sc.punkte[iMax].soll;
    var minOk = [60,180,300].some(function (g) { return Math.abs(gradMin - g) < 8; });
    var maxOk = [0,120,240,360].some(function (g) { return Math.abs(gradMax - g) < 8; });
    pruef("Minimum steht gestaffelt", minOk, gradMin.toFixed(0) + " Grad");
    pruef("Maximum steht ekliptisch", maxOk, gradMax.toFixed(0) + " Grad");

    var barriere = Math.max.apply(null, E) - Math.min.apply(null, E);
    pruef("Barriere in der richtigen Groessenordnung", barriere > 1.5 && barriere < 5.0,
          barriere.toFixed(3) + " kcal/mol (gemessen 2.9)");

    // Multiplikator gegen finite Differenz: mult = dE/dq0 im Bogenmass.
    // Bewusst mit eigener, feiner Schrittweite von 0.5 Grad statt mit den
    // 15-Grad-Punkten der Kurve - ueber 15 Grad hat die zentrale Differenz bei
    // einem cos(3phi)-Verlauf schon 10 Prozent Abschneidefehler, und man
    // pruefte dann die Naeherung statt den Code.
    var phi0 = 30, h = 0.5;
    function ePunkt(g) {
        M.laden("2\n\nC 0 0 0\nC 1.54 0 0\n"); M.absaettigen(); M.optimiere();
        var d2 = M.molekuel().atome.map(function (a) { return a.id; });
        return M.zwangOptimiere([{ typ: "dieder",
            ids: [d2[2], d2[0], d2[1], d2[5]], wert: g }], 20000, FEIN);
    }
    var eM = ePunkt(phi0 - h).E, eP = ePunkt(phi0 + h).E, mid = ePunkt(phi0);
    var numAbl = (eP - eM) / (2 * h * Math.PI/180);
    pruef("Lagrange-Multiplikator stimmt mit dE/dq ueberein",
          Math.abs(numAbl - mid.mult[0]) / Math.abs(numAbl) < 0.02,
          "analytisch " + mid.mult[0].toFixed(4) + ", numerisch " + numAbl.toFixed(4));

    // dE/dq in der Tabelle ist je Grad, nicht je Bogenmass, und stimmt mit
    // der Steigung der Kurve selbst ueberein - derselben Rechnung, die die
    // Seite fuer Scans vom Server macht. Bei 15 Grad Schritt und cos(3phi)
    // hat die zentrale Differenz rund 10 Prozent Abschneidefehler.
    pruef("dE/dq ist der Multiplikator, umgerechnet auf Grad",
          sc.punkte.every(function (p) {
              return Math.abs(p.dEdq - p.mult[0] * Math.PI / 180) < 1e-12; }),
          "Punkt 1: " + sc.punkte[1].dEdq.toFixed(5) + " kcal/mol/Grad");
    var fd = M._steigungAusKurve("dieder", sc.punkte.map(function (p) { return p.ist; }), E);
    var groesste = 0, abw = 0;
    sc.punkte.forEach(function (p, n) {
        groesste = Math.max(groesste, Math.abs(p.dEdq));
        if (n > 0 && n < N - 1) abw = Math.max(abw, Math.abs(fd[n] - p.dEdq));
    });
    pruef("dE/dq aus der Kurve stimmt mit dem Multiplikator ueberein", abw / groesste < 0.15,
          "groesste Abweichung " + (100 * abw / groesste).toFixed(1) + " % des Groesstwerts");
    var scheitel = M._scheitelSuchen(sc.punkte).map(function (n) { return sc.punkte[n].soll; });
    // 360 Grad ist ebenfalls ekliptisch; ob der Endpunkt mitzaehlt, haengt
    // am Vorzeichen eines dE/dq, das dort fast null ist.
    function ekliptisch(g) { return [0, 120, 240, 360].some(function (e) { return Math.abs(g - e) < 1; }); }
    pruef("Scheitel (dE/dq + nach -) liegen ekliptisch, 120 und 240 Grad dabei",
          scheitel.every(ekliptisch) && scheitel.indexOf(120) >= 0 && scheitel.indexOf(240) >= 0,
          scheitel.join(", ") + " Grad");

    // Vorwaerts und rueckwaerts muessen dieselbe Kurve geben
    M.laden("2\n\nC 0 0 0\nC 1.54 0 0\n"); M.absaettigen(); M.optimiere();
    var sr = M.scan([{ typ: "dieder", ids: dieder, wert: 0 }], 0, 360, 0, N, FEIN);
    var hyst = 0;
    for (i = 0; i < N; i++) hyst = Math.max(hyst, Math.abs(E[i] - sr.punkte[N-1-i].E));
    pruef("vorwaerts und rueckwaerts geben dieselbe Kurve", hyst < 1e-3,
          "groesster Unterschied " + hyst.toExponential(2) + " kcal/mol");

    // Trajektorie
    var traj = sc.alsTrajektorie();
    var kopfzeilen = traj.split("\n").filter(function (z) { return z.trim() === "8"; }).length;
    pruef("Trajektorie hat ein Bild je Scanpunkt", kopfzeilen === N,
          kopfzeilen + " Bilder mit je 8 Atomen");
    M.laden(traj);
    pruef("Trajektorie laesst sich wieder einlesen", M.molekuel().atome.length === 8,
          M.molekuel().atome.length + " Atome im ersten Bild");

    // Der Knopf, der genau diese Trajektorie herausgibt, muss nach einem Scan
    // auch da sein. Er hing einmal am Titeltext der Schublade ("Scan"), und
    // der xtb-Scan heisst "Scan (GFN2-xTB)" - der Knopf fehlte damit
    // ausgerechnet dort, wo die Trajektorie das einzige Ergebnis ist, das die
    // Rechnung hinterlaesst. Jetzt sagt es der Aufrufer ausdruecklich.
    var knopf = document.getElementById("btnTraj");
    pruef("nach einem Scan gibt es den Knopf fuer die Trajektorie",
          knopf && knopf.style.display !== "none",
          "display = '" + (knopf ? knopf.style.display : "(fehlt)") + "'");

    var csv = sc.alsCsv().split("\n");
    pruef("CSV hat Kopf und eine Zeile je Punkt", csv.length >= N + 2,
          (csv.length - 3) + " Datenzeilen");
})();

// ---- Scan: Ethen verdrillen ----
// Ein einzelner Dieder H-C-C-H dreht ein Ethen nicht: jede Methode biegt dann
// das eine H aus der Ebene, der zweite Dieder bleibt stehen, und um 140 Grad
// springt der Weg auf den anderen Ast. Mit dem Partnerdieder im Gleichschritt
// dreht sich die ganze CH2-Gruppe, und die Kurve ist symmetrisch um 90 Grad.
block("Ethen verdrillen", function () {
    M.laden("2\n\nC 0 0 0\nC 1.34 0 0\n");
    M.molekuel().bindungen[0].ordnung = 2;
    M.absaettigen(); M.optimiere();
    var A = M.molekuel().atome, id = A.map(function (a) { return a.id; });
    // H an C1 sind 2, 3; an C2 4, 5. Gescannt wird ein cis-Paar.
    var cis = Math.abs(M.messen(2, 0, 1, 4)) < 90 ? 4 : 5;
    var d = [id[2], id[0], id[1], id[cis]];
    var p = M._partnerDieder(d);
    var erwartet = [id[3], id[0], id[1], id[cis === 4 ? 5 : 4]];
    pruef("Partnerdieder wird gefunden", p && p.join() === erwartet.join(),
          p ? p.join("-") : "keiner");

    var N = 19;
    var sc = M.scan([{ typ: "dieder", ids: d, wert: 0 }], 0, 0, 180, N, 1e-3, p);
    var E = sc.punkte.map(function (q) { return q.E; });
    var asym = 0, monoton = true;
    for (var i = 0; i < 9; i++) {
        asym = Math.max(asym, Math.abs(E[i] - E[N - 1 - i]));
        if (E[i + 1] < E[i] - 1e-6) monoton = false;
    }
    // Das Kraftfeld hat keinen Inversionsterm: die CH2-Gruppen duerfen auch
    // mit beiden Diedern fest pyramidal werden, und die Kurve wird dort nicht
    // ganz symmetrisch. Geprueft wird deshalb, was der Partner leistet: kein
    // Sprung mehr, und am Ende wieder das planare Ethen.
    var schritt = 0;
    for (var i = 0; i + 1 < N; i++) schritt = Math.max(schritt, Math.abs(E[i + 1] - E[i]));
    pruef("mit Partner: kein Sprung in der Kurve", schritt < 2.5,
          "groesster Schritt " + schritt.toFixed(2) + " kcal/mol, Barriere " +
          (Math.max.apply(null, E) - E[0]).toFixed(1));
    pruef("mit Partner: bei 180 Grad wieder das Ausgangsethen",
          Math.abs(E[N - 1] - E[0]) < 0.01, (E[N - 1] - E[0]).toExponential(1));
    var pm = M.koord(p);
    pruef("mit Partner: der zweite Dieder ist mitgelaufen",
          pm && Math.abs(Math.abs(pm.anzeige) - 180) < 0.5, pm ? pm.anzeige.toFixed(2) + " Grad" : "-");

    // Ohne Partner sieht man den Fehler, um den es geht - ein Sprung.
    M.laden("2\n\nC 0 0 0\nC 1.34 0 0\n");
    M.molekuel().bindungen[0].ordnung = 2;
    M.absaettigen(); M.optimiere();
    id = M.molekuel().atome.map(function (a) { return a.id; });
    cis = Math.abs(M.messen(2, 0, 1, 4)) < 90 ? 4 : 5;
    var allein = M.scan([{ typ: "dieder", ids: [id[2], id[0], id[1], id[cis]], wert: 0 }],
                        0, 0, 180, N, 1e-3);
    var E2 = allein.punkte.map(function (q) { return q.E; }), sprung = 0;
    for (i = 0; i + 1 < N; i++) sprung = Math.max(sprung, Math.abs(E2[i + 1] - E2[i]));
    pruef("ohne Partner springt die Kurve (der Fehler, um den es geht)", sprung > 2 * schritt,
          "groesster Schritt " + sprung.toFixed(1) + " gegen " + schritt.toFixed(1) + " kcal/mol");

    // Methanol: das O hat keinen weiteren Nachbarn - kein Partner.
    M.laden("6\n\nC 0 0 0\nO 1.43 0 0\nH 1.75 0.9 0\nH -0.36 -1.03 0\nH -0.36 0.51 0.89\nH -0.36 0.51 -0.89\n");
    id = M.molekuel().atome.map(function (a) { return a.id; });
    pruef("Methanol H-O-C-H: kein Partner", M._partnerDieder([id[2], id[1], id[0], id[3]]) === null);
});

// ---- Scan im Gleichschritt: der Auftrag an den Server ----
block("Gleichschritt im Auftrag", function () {
    M.laden("2\n\nC 0 0 0\nC 1.34 0 0\n");
    M.molekuel().bindungen[0].ordnung = 2;
    M.absaettigen(); M.optimiere();
    var id = M.molekuel().atome.map(function (a) { return a.id; });
    var cis = Math.abs(M.messen(2, 0, 1, 4)) < 90 ? 4 : 5;
    M._zwaenge().length = 0;
    M._zwaenge().push({ typ: "dieder", ids: [id[2], id[0], id[1], id[cis]], wert: 0 });
    document.getElementById("scanWelche").innerHTML = '<option value="0">x</option>';
    document.getElementById("scanGruppe").checked = true;
    var gesendet = null, fetchAlt = window.fetch;
    window.fetch = function (url, opt) {
        gesendet = JSON.parse(opt.body);
        return new Promise(function () {});        // nie fertig - es geht nur ums Senden
    };
    var aus = document.getElementById("rechnerArt");
    aus.value = "pm6"; aus.dispatchEvent(new Event("change"));
    var r = M._rechner(); r.url = "x"; r.laeuft = false;
    document.getElementById("scanVon").value = "0";
    document.getElementById("scanBis").value = "180";
    document.getElementById("btnScan").click();
    window.fetch = fetchAlt;
    pruef("Scan schickt den Partner im Gleichschritt",
          gesendet && gesendet.zwaenge.length === 2 &&
          JSON.stringify(gesendet.scan.gleichschritt) === "[1]" &&
          gesendet.zwaenge[1].atome[0] === 4 && gesendet.zwaenge[1].wert === 0,
          gesendet ? JSON.stringify({ z: gesendet.zwaenge, s: gesendet.scan }) : "nichts gesendet");
    document.getElementById("scanGruppe").checked = false;
    gesendet = null;
    window.fetch = function (url, opt) { gesendet = JSON.parse(opt.body); return new Promise(function () {}); };
    M._rechner().laeuft = false;
    document.getElementById("btnScan").disabled = false;
    document.getElementById("btnScan").click();
    window.fetch = fetchAlt;
    pruef("ohne Haken: nur die eine Bedingung",
          gesendet && gesendet.zwaenge.length === 1 && !gesendet.scan.gleichschritt);
    document.getElementById("scanGruppe").checked = true;
    M._rechner().laeuft = false;
    ["btnOpt", "btnScan", "btnFreq", "btnEinzelpunkt"].forEach(function (b) {
        document.getElementById(b).disabled = false; });
    M._zwaenge().length = 0;
    aus.value = "kraftfeld"; aus.dispatchEvent(new Event("change"));
});

// ---- Oberflaeche: Messen, Zwang, Schieben ----
block("Oberflaeche", function () {
    var leinwand = M._leinwand();
    function tipp(art, x, y) {
        leinwand.dispatchEvent(new PointerEvent(art, {
            clientX: x, clientY: y, pointerId: 1, bubbles: true, button: 0 }));
    }
    function klick(p) { tipp("pointerdown", p.x, p.y); tipp("pointerup", p.x, p.y); }

    // Definierte Ausgangslage: die Schublade eines vorigen Laufs laesst der
    // 3D-Flaeche sonst einen 756x151-Streifen, in dem sich die Kugeln in der
    // Projektion ueberlappen - dann prueft man die Blickrichtung statt das
    // Auswahlverhalten.
    document.getElementById("schublade").open = false;
    // Drei weit auseinanderliegende Atome, keine Wasserstoffe, aus demselben Grund.
    document.getElementById("autoH").checked = false;
    M.laden("3\n\nC 0 0 0\nC 3.0 0 0\nC 0 3.0 0\n");
    document.getElementById("wkzMessen").click();

    // Senkrecht auf die xy-Ebene schauen, in der die drei Atome liegen: mit
    // theta = pi/2 und phi = 0 steht die Kamera auf der z-Achse. Vorherige
    // Bloecke haben die Kamera gedreht, und schraeg von der Seite liegen zwei
    // der drei Kugeln nur drei Pixel auseinander.
    M._blickSetzen(Math.PI/2, 0);
    klick(M._schirm(0));
    klick(M._schirm(1));
    var ids = M.auswahl().atome;
    pruef("Messen sammelt Atome in der Reihenfolge des Anklickens",
          ids.length === 2 && ids[0] === M.molekuel().atome[0].id
                           && ids[1] === M.molekuel().atome[1].id,
          ids.length + " Atome");
    pruef("zwei Atome ergeben einen Abstand",
          M.koord(ids) && M.koord(ids).typ === "abstand" &&
          Math.abs(M.koord(ids).anzeige - 3.0) < 1e-6,
          M.koord(ids) ? M.koord(ids).anzeige.toFixed(4) + " A" : "-");
    pruef("das Messfeld zeigt den Wert",
          document.getElementById("messZeile").style.display === "flex" &&
          document.getElementById("messName").textContent === "Abstand",
          document.getElementById("messWert").value);

    klick(M._schirm(1));
    pruef("nochmaliges Antippen nimmt das Atom heraus", M.auswahl().atome.length === 1,
          M.auswahl().atome.length + " Atome");

    klick(M._schirm(1));
    klick(M._schirm(2));
    pruef("drei Atome ergeben einen Winkel",
          M.auswahl().atome.length === 3 &&
          M.koord(M.auswahl().atome).typ === "winkel" &&
          Math.abs(M.koord(M.auswahl().atome).anzeige - 45) < 1e-6,
          M.auswahl().atome.length + " Atome, " +
          (M.koord(M.auswahl().atome) || {}).anzeige);

    // Ab hier wird die Auswahl gesetzt statt geklickt: geprueft werden die
    // Rechenwege, nicht die Trefferwahrscheinlichkeit in der Projektion.
    M.laden("2\n\nC 0 0 0\nC 1.54 0 0\n");
    document.getElementById("autoH").checked = true;
    M.absaettigen(); M.optimiere();
    var id = M.molekuel().atome.map(function (a) { return a.id; });
    var aus = M.auswahl();
    aus.atome = [id[2], id[0], id[1], id[5]];
    M.zeigeAuswahl();

    pruef("vier Atome ergeben einen Diederwinkel",
          M.koord(aus.atome).typ === "dieder",
          M.koord(aus.atome).anzeige.toFixed(2) + " Grad");

    document.getElementById("messWert").value = "35";
    document.getElementById("btnMessSetzen").click();
    pruef("Setzen ueber die Oberflaeche wirkt",
          Math.abs(M.koord(aus.atome).anzeige - 35) < 1e-6,
          M.koord(aus.atome).anzeige.toFixed(6) + " Grad");

    document.getElementById("btnAlsZwang").click();
    pruef("Zwang erscheint in der Liste",
          /Diederwinkel/.test(document.getElementById("zwangListe").textContent),
          document.getElementById("zwangListe").textContent.trim().slice(0, 30));

    var rz = M.zwangOptimiere([{ typ: "dieder", ids: aus.atome, wert: 35 }], 20000, 1e-4);
    var endlich = M.molekuel().atome.every(function (a) {
        return isFinite(a.x) && isFinite(a.y) && isFinite(a.z); });
    pruef("Zwangsoptimierung liefert endliche Koordinaten", endlich, "alle endlich");
    pruef("Optimierung haelt den Zwang",
          rz.konvergiert && Math.abs(M.koord(aus.atome).anzeige - 35) < 1e-6,
          M.koord(aus.atome).anzeige.toFixed(6) + " Grad");

    // Falsche Atomzahl muss auffallen, nicht stillschweigend NaN erzeugen.
    var geworfen = false;
    try { M.zwangOptimiere([{ typ: "dieder", ids: aus.atome.slice(0, 3), wert: 35 }]); }
    catch (e) { geworfen = /braucht 4 Atome/.test(e.message); }
    pruef("Zwang mit falscher Atomzahl wird abgewiesen", geworfen,
          geworfen ? "Ausnahme mit klarer Meldung" : "still durchgelaufen");

    // Messen hat die Rolle des frueheren Werkzeugs "Auswahl" mitbekommen: ein
    // Klick auf die Bindung nimmt ihre beiden Atome, also den Abstand.
    document.getElementById("wkzMessen").click();
    var m0 = M._schirm(0), m1 = M._schirm(1);
    klick({ x: m0.x*0.25 + m1.x*0.75, y: m0.y*0.25 + m1.y*0.75 });
    var bids = M.auswahl().atome;
    pruef("Messen: Klick auf die Bindung waehlt ihre beiden Atome",
          bids.length === 2 && M.koord(bids) && M.koord(bids).typ === "abstand",
          bids.length + " Atome, " + ((M.koord(bids) || {}).typ || "-"));

    // Verschieben: Klick auf eine Bindung waehlt das Fragment auf dieser Seite
    document.getElementById("wkzSchieben").click();
    var a0 = M._schirm(0), a1 = M._schirm(1);
    klick({ x: a0.x*0.25 + a1.x*0.75, y: a0.y*0.25 + a1.y*0.75 });
    pruef("Klick auf die Bindung waehlt ein Fragment",
          M.auswahl().atome.length === 4,
          M.auswahl().atome.length + " Atome gewaehlt");

    document.getElementById("wkzZeichnen").click();
});

// ---- Elementwahl: das Periodensystem haengt am Zeichenwerkzeug ----
block("Elementwahl", function () {
    var wahl  = document.getElementById("elementWahl");
    var knopf = document.getElementById("btnElement");
    var feld  = document.getElementById("pseKlapp");

    document.getElementById("wkzZeichnen").click();
    pruef("im Zeichenwerkzeug steht der Elementknopf da", wahl.hidden === false,
          wahl.hidden ? "verborgen" : "sichtbar");
    pruef("das Periodensystem ist zunaechst zugeklappt", feld.hidden === true,
          feld.hidden ? "zu" : "offen");

    knopf.click();
    var zellen = document.querySelectorAll("#pse .el").length;
    pruef("der Knopf klappt das ganze Periodensystem auf",
          feld.hidden === false && zellen === 118, zellen + " Zellen");

    document.querySelector('#pse .el[data-z="8"]').click();
    pruef("ein Klick waehlt das Element und schliesst das Feld gleich wieder",
          feld.hidden === true &&
          document.getElementById("elementName").textContent === "Sauerstoff (O)",
          document.getElementById("elementName").textContent +
          (feld.hidden ? ", zu" : ", offen"));

    // Ein getipptes Symbol muss auf demselben Knopf landen: bei zugeklapptem
    // Feld ist er die einzige Anzeige des gewaehlten Elements.
    // Das "q" leert nur den Tipppuffer der vorigen Bloecke - sonst koennte der
    // Rest daraus mit dem "n" ein Zweibuchstabensymbol bilden.
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "q", bubbles: true }));
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "n", bubbles: true }));
    pruef("ein getipptes Symbol steht ebenfalls auf dem Knopf",
          document.getElementById("elementName").textContent === "Stickstoff (N)",
          document.getElementById("elementName").textContent);

    knopf.click();
    document.getElementById("wkzMessen").click();
    pruef("die uebrigen Werkzeuge nehmen Knopf und Feld mit",
          wahl.hidden === true && feld.hidden === true,
          "Knopf " + (wahl.hidden ? "weg" : "da") +
          ", Feld " + (feld.hidden ? "zu" : "offen"));

    document.getElementById("wkzZeichnen").click();
    document.getElementById("btnElement").click();
    document.body.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true }));
    pruef("ein Klick daneben schliesst das Feld", feld.hidden === true,
          feld.hidden ? "zu" : "offen");
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "c", bubbles: true }));
});

// ---- Diagramm ----
block("Diagramm", function () {
    M.beispiel("wasser");
    var vor = M.zwangOptimiere([], 20000);
    pruef("Optimierung zeichnet einen Energieverlauf auf",
          vor.verlauf.length > 1 &&
          vor.verlauf[0].E >= vor.verlauf[vor.verlauf.length-1].E,
          vor.verlauf.length + " Schritte, E " + vor.verlauf[0].E.toFixed(3) +
          " -> " + vor.verlauf[vor.verlauf.length-1].E.toFixed(3));

    // Der weisse Grund muss IM Bitmap liegen, sonst ist das PNG durchsichtig.
    var lein = document.getElementById("graph");
    var c = lein.getContext("2d");
    var eck = c.getImageData(2, 2, 1, 1).data;
    pruef("Graph hat einen deckenden weissen Grund",
          eck[3] === 255 && eck[0] > 250 && eck[1] > 250 && eck[2] > 250,
          "RGBA " + Array.prototype.join.call(eck, ","));

    // und es wird wirklich etwas gezeichnet
    var daten = c.getImageData(0, 0, lein.width, lein.height).data;
    var farbig = 0;
    for (var i = 0; i < daten.length; i += 4) {
        if (daten[i] < 200 || daten[i+1] < 200 || daten[i+2] < 200) farbig++;
    }
    pruef("Graph ist nicht leer", farbig > 200, farbig + " gezeichnete Bildpunkte");
});

// ---- Punkte der Kurve anklicken ----
block("Kurvenpunkte", function () {
    var FEIN = 1e-4;
    document.getElementById("schublade").open = true;

    // --- Scan: Klick trifft den richtigen Punkt ---
    M.laden("2\n\nC 0 0 0\nC 1.54 0 0\n"); M.absaettigen(); M.optimiere();
    var id = M.molekuel().atome.map(function (a) { return a.id; });
    var dieder = [id[2], id[0], id[1], id[5]];
    var sc = M.scan([{ typ: "dieder", ids: dieder, wert: 0 }], 0, 0, 120, 13, FEIN);

    var ziel = 4;                                  // 40 Grad
    var pix = M._pixelFuerPunkt(ziel);
    var getroffen = M._graphKlick(pix.x, pix.y);
    pruef("Klick im Graphen trifft den Punkt darunter", getroffen === ziel,
          "geklickt " + ziel + ", getroffen " + getroffen);
    pruef("die Geometrie des Punktes steht im Bild",
          Math.abs(M.koord(dieder).anzeige - sc.punkte[ziel].soll) < 1e-6,
          M.koord(dieder).anzeige.toFixed(6) + " gegen " + sc.punkte[ziel].soll.toFixed(6));
    pruef("die Energie passt zur Geometrie",
          Math.abs(M.energie() - sc.punkte[ziel].E) < 1e-6,
          "neu gerechnet " + M.energie().toFixed(6) + ", gespeichert " +
          sc.punkte[ziel].E.toFixed(6));

    // Quer ueber die Kurve: Energie und Geometrie duerfen nie auseinanderlaufen
    var schlimm = 0;
    [0, 3, 6, 9, 12].forEach(function (n) {
        M.punktZeigen(n);
        schlimm = Math.max(schlimm, Math.abs(M.energie() - sc.punkte[n].E));
    });
    pruef("Energie und Geometrie gehoeren ueberall zusammen", schlimm < 1e-6,
          "groesste Abweichung " + schlimm.toExponential(2));

    // --- Tabelle und Graph zeigen dasselbe ---
    M.punktZeigen(7);
    var markiert = document.querySelectorAll("#tabelle tr.gewaehlt");
    pruef("die Tabellenzeile ist markiert",
          markiert.length === 1 && parseInt(markiert[0].dataset.nr, 10) === 7,
          markiert.length + " Zeile(n), Nr " +
          (markiert[0] ? markiert[0].dataset.nr : "-"));

    // Die markierte Zeile muss auch sichtbar sein - bei 25 Punkten in einem
    // 190 px hohen Kasten steht sie sonst ausserhalb.
    M.punktZeigen(12);                       // letzter Punkt dieses Scans
    var kasten = document.getElementById("tabelle");
    var letzteZeile = document.querySelector('#tabelle tr[data-nr="12"]');
    var rK = kasten.getBoundingClientRect(), rZ = letzteZeile.getBoundingClientRect();
    pruef("die markierte Zeile wird sichtbar gescrollt",
          rZ.top >= rK.top - 1 && rZ.bottom <= rK.bottom + 1,
          "Zeile " + rZ.top.toFixed(0) + ".." + rZ.bottom.toFixed(0) +
          " im Kasten " + rK.top.toFixed(0) + ".." + rK.bottom.toFixed(0));
    M.punktZeigen(7);

    // Klick in der Tabelle wirkt zurueck
    var zeile = document.querySelector('#tabelle tr[data-nr="2"]');
    zeile.dispatchEvent(new MouseEvent("click", { bubbles: true }));
    pruef("Klick in der Tabelle waehlt den Punkt", M.gewaehlterPunkt() === 2,
          "gewaehlt: " + M.gewaehlterPunkt());

    // --- Topologie ueberlebt das Zurueckholen ---
    M.beispiel("benzol");
    var vorB = M.molekuel().bindungen.map(function (b) { return b.ordnung; });
    var scB = M.scan([{ typ: "abstand",
        ids: [M.molekuel().atome[0].id, M.molekuel().atome[1].id], wert: 1.40 }],
        0, 1.40, 1.50, 5, FEIN);
    M.punktZeigen(3);
    var nachB = M.molekuel().bindungen.map(function (b) { return b.ordnung; });
    pruef("Bindungsordnungen ueberleben das Zurueckholen",
          nachB.length === vorB.length &&
          nachB.every(function (o, i) { return o === vorB[i]; }),
          "vorher [" + vorB.join("") + "] nachher [" + nachB.join("") + "]");

    // --- Undo blaettert nicht mit ---
    M.laden("2\n\nC 0 0 0\nC 1.54 0 0\n"); M.absaettigen(); M.optimiere();
    id = M.molekuel().atome.map(function (a) { return a.id; });
    dieder = [id[2], id[0], id[1], id[5]];
    M.scan([{ typ: "dieder", ids: dieder, wert: 0 }], 0, 0, 120, 13, FEIN);
    var vorBlaettern = M.koord(dieder).anzeige;
    [1,2,3,4,5,6,7,8,9,10].forEach(function (n) { M.punktZeigen(n); });
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "z", ctrlKey: true, bubbles: true }));
    pruef("ein Strg+Z fuehrt hinter das ganze Blaettern zurueck",
          Math.abs(M.koord(dieder).anzeige - vorBlaettern) < 1e-6,
          "vorher " + vorBlaettern.toFixed(4) + ", nach Undo " +
          M.koord(dieder).anzeige.toFixed(4));

    // --- Optimierungsverlauf: letzter Punkt zeigt wirklich das Ende ---
    M.beispiel("ethanol");
    M.molekuel().atome.forEach(function (a, i) {
        a.x += 0.25*Math.sin(i*1.7); a.y += 0.2*Math.cos(i*2.3); a.z += 0.15*Math.sin(i*3.1);
    });
    var ro = M.zwangOptimiere([], 20000, FEIN);
    pruef("der Optimierungslauf hat eine Tabelle",
          document.querySelectorAll("#tabelle tr[data-nr]").length === ro.verlauf.length,
          document.querySelectorAll("#tabelle tr[data-nr]").length + " Zeilen bei " +
          ro.verlauf.length + " Schritten");

    M.punktZeigen(ro.verlauf.length - 1);
    pruef("der letzte Punkt zeigt die konvergierte Geometrie",
          Math.abs(M.energie() - ro.verlauf[ro.verlauf.length-1].E) < 1e-6,
          "neu " + M.energie().toFixed(6) + ", Endenergie " +
          ro.verlauf[ro.verlauf.length-1].E.toFixed(6));

    // --- Ausduennung bei langen Laeufen ---
    M.beispiel("benzol");
    M.molekuel().atome.forEach(function (a, i) {
        a.x += 0.4*Math.sin(i*2.1); a.y += 0.35*Math.cos(i*1.3); a.z += 0.3*Math.sin(i*2.7);
    });
    var rl = M.zwangOptimiere([], 20000, 1e-9);        // erzwingt viele Schritte
    var bilder = M._bilder();
    pruef("lange Laeufe werden ausgeduennt",
          rl.verlauf.length > 512 ? bilder.length <= 513 : bilder.length === rl.verlauf.length,
          rl.verlauf.length + " Schritte, " + bilder.length + " Bilder gehalten");
    pruef("erstes und letztes Bild sind dabei",
          bilder[0].schritt === 0 &&
          bilder[bilder.length-1].schritt === rl.verlauf[rl.verlauf.length-1].schritt,
          "Schritt " + bilder[0].schritt + " bis " + bilder[bilder.length-1].schritt);

    // --- Pfeiltasten ---
    M.punktZeigen(5);
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowRight", bubbles: true }));
    var nachRechts = M.gewaehlterPunkt();
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowLeft", bubbles: true }));
    pruef("Pfeiltasten blaettern durch die Punkte",
          nachRechts === 6 && M.gewaehlterPunkt() === 5,
          "5 -> " + nachRechts + " -> " + M.gewaehlterPunkt());

    // --- Ein neuer Lauf raeumt die Punkte des vorigen weg ---
    // Der Graph zeigte waehrend eines laufenden Scans zwar den neuen, aber
    // punkteQuelle() bevorzugt letzterScan - und den setzte scanStarten()
    // nicht zurueck. Ein Klick in die Tabelle holte damit die Geometrie des
    // *vorigen* Scans, die zum Molekuel auf dem Schirm nichts mehr zu tun
    // haben muss. Faellt nicht auf, weil die Kurve richtig aussieht.
    M.laden("2\n\nC 0 0 0\nC 1.54 0 0\n"); M.absaettigen(); M.optimiere();
    var idN = M.molekuel().atome.map(function (a) { return a.id; });
    M.scan([{ typ: "dieder", ids: [idN[2], idN[0], idN[1], idN[5]], wert: 0 }],
           0, 0, 120, 13, FEIN);
    var vorPunkte = M._kurvenPunkte();

    M._zwaenge().length = 0;
    M._zwaenge().push({ typ: "dieder", ids: [idN[2], idN[0], idN[1], idN[5]], wert: 0 });
    document.getElementById("scanWelche").innerHTML = '<option value="0">x</option>';
    document.getElementById("scanVon").value = "0";
    document.getElementById("scanBis").value = "60";
    document.getElementById("scanPunkte").value = "7";
    document.getElementById("btnScan").click();          // startet den Scan
    var nachStart = M._kurvenPunkte();
    document.getElementById("btnScan").click();          // und haelt ihn an
    M._zwaenge().length = 0;

    pruef("ein neuer Scan raeumt die Punkte des vorigen weg",
          vorPunkte === 13 && nachStart === 0,
          "vorher " + vorPunkte + " Punkte, nach dem Start " + nachStart);

    document.getElementById("schublade").open = false;
});

// ---- Methodenwahl ----
// Kraftfeld und PM6 teilen sich dieselben Knoepfe. Was der Dienst bekommt,
// entscheidet allein die Auswahl - und genau das wird hier geprueft, weil ein
// Auftrag mit der falschen Methode nicht scheitert, sondern eine andere
// richtige Antwort liefert. GFN2-xTB ist abgeschaltet und darf nicht mehr
// zur Wahl stehen.
block("Methodenwahl", function () {
    var aus = document.getElementById("rechnerArt");
    function waehle(wert) {
        aus.value = wert;
        aus.dispatchEvent(new Event("change", { bubbles: true }));
    }
    M.laden("3\n\nO 0 0 0.117\nH 0 0.757 -0.469\nH 0 -0.757 -0.469\n");

    var werte = Array.prototype.map.call(aus.options, function (o) { return o.value; });
    pruef("zur Wahl stehen Kraftfeld und PM6, kein xTB",
          werte.join() === "kraftfeld,pm6", werte.join(", "));
    pruef("kein Diradikal-Schalter mehr", !document.getElementById("pm6Biradikal"));

    // Neuladen: der Browser stellt die Auswahl auf PM6 zurueck, ohne change.
    // Danach zeigte die Auswahl PM6, und gerechnet wurde mit dem Kraftfeld.
    pruef("beim Start steht das Kraftfeld in Auswahl und Zustand",
          aus.value === "kraftfeld" && M._rechner().art === "kraftfeld");
    pruef("der Browser soll die Rechnerwahl nicht wiederherstellen",
          aus.getAttribute("autocomplete") === "off" &&
          document.getElementById("pm6Uhf").getAttribute("autocomplete") === "off");
    aus.value = "pm6";                                  // wie wiederhergestellt
    document.getElementById("rechnerLoesung").value = "wasser";
    document.getElementById("pm6Uhf").checked = true;
    document.getElementById("ladung").value = "-1";
    document.getElementById("multiplizitaet").value = "3";
    M._rechnerZuruecksetzen();
    pruef("Zuruecksetzen stellt Ladung 0 und Multiplizitaet 1 (geschlossenschalig)",
          document.getElementById("ladung").value === "0" &&
          document.getElementById("multiplizitaet").value === "1" &&
          M._auftragKopf("sp").uhf === 0,
          document.getElementById("ladung").value + " / " +
          document.getElementById("multiplizitaet").value);
    pruef("der Browser soll Ladung und Multiplizitaet nicht wiederherstellen",
          document.getElementById("ladung").getAttribute("autocomplete") === "off" &&
          document.getElementById("multiplizitaet").getAttribute("autocomplete") === "off");
    pruef("Zuruecksetzen bringt Auswahl und Zustand zusammen auf das Kraftfeld",
          aus.value === "kraftfeld" && M._rechner().art === "kraftfeld" &&
          document.getElementById("dienstFelder").style.display === "none" &&
          document.getElementById("rechnerLoesung").value === "" &&
          !document.getElementById("pm6Uhf").checked &&
          document.getElementById("btnOpt").textContent === "Optimieren",
          aus.value + " / " + M._rechner().art);

    waehle("kraftfeld");
    pruef("Kraftfeld blendet die Dienstfelder aus",
          document.getElementById("dienstFelder").style.display === "none" &&
          document.getElementById("btnOpt").textContent === "Optimieren",
          "Knopf: " + document.getElementById("btnOpt").textContent);

    waehle("pm6");
    pruef("PM6 blendet Dienstfelder und UHF-Singulett ein",
          document.getElementById("dienstFelder").style.display === "block" &&
          document.getElementById("pm6Felder").style.display === "block" &&
          /PM6/.test(document.getElementById("btnOpt").textContent),
          "Knopf: " + document.getElementById("btnOpt").textContent);
    var a = M._auftragKopf("opt");
    pruef("PM6 schickt methode=pm6", a.methode === "pm6" && !("biradikal" in a),
          JSON.stringify({ methode: a.methode }));

    // UHF-Singulett ist ein Singulett: die Multiplizitaet zaehlt nur ohne ihn.
    document.getElementById("multiplizitaet").value = "3";
    a = M._auftragKopf("sp");
    pruef("Multiplizitaet 3 gibt zwei ungepaarte Elektronen", a.uhf === 2 && !a.uhf_singulett,
          "uhf=" + a.uhf);
    document.getElementById("multiplizitaet").value = "1";

    // Was der Dienst nicht hat, soll in der Liste stehen - nicht erst beim
    // Druecken herauskommen.
    M._rechner().koennen = { gfn2: false, pm6: false };
    M._methodenListeAuffrischen();
    pruef("fehlende Methode wird in der Liste benannt",
          /nicht eingerichtet/.test(aus.options[1].textContent), aus.options[1].textContent);
    M._rechner().koennen = null;
    M._methodenListeAuffrischen();
    pruef("ohne Auskunft wird nichts behauptet",
          !/nicht eingerichtet/.test(aus.options[1].textContent), aus.options[1].textContent);

    waehle("kraftfeld");
});

// ---- Anbindung des Rechendienstes ----
// Geprueft wird ohne Netz: das Zerlegen der Antwort und das Verpacken in die
// Gestalt, die Kurve und Tabelle erwarten. Der Dienst selbst laesst sich hier
// nicht nachstellen, das Verarbeiten der Antwort dafuer vollstaendig - und
// das ist die Seite, die beide Methoden gemeinsam haben.
block("Rechendienst-Anbindung", function () {
    var TRAJ =
        "6\n energy: -6.271260191204 xtb: 6.7.1\n" +
        "C  0.000000  0.000000  0.000000\n" +
        "C  1.316200  0.000000  0.000000\n" +
        "H -0.564000  0.921000  0.000000\n" +
        "H -0.564000 -0.921000  0.000000\n" +
        "H  1.880200  0.921000  0.000000\n" +
        "H  1.880200 -0.921000  0.000000\n" +
        "6\n energy: -6.231400000000 xtb: 6.7.1\n" +
        "C  0.000000  0.000000  0.000000\n" +
        "C  1.337700  0.000000  0.000000\n" +
        "H -0.564000  0.921000  0.000000\n" +
        "H -0.564000 -0.921000  0.000000\n" +
        "H  1.901700  0.000000  0.921000\n" +
        "H  1.901700  0.000000 -0.921000\n";

    var b = M._trajektorieLesen(TRAJ);
    pruef("Trajektorie wird in Bilder zerlegt", b.length === 2, b.length + " Bilder");
    pruef("Energien werden gelesen",
          Math.abs(b[0].E0 + 6.271260191204) < 1e-12 &&
          Math.abs(b[1].E0 + 6.2314) < 1e-12,
          b[0].E0 + " / " + b[1].E0);
    pruef("Koordinaten werden gelesen",
          b[0].pos.length === 18 && Math.abs(b[0].pos[3] - 1.3162) < 1e-5,
          "C2 bei x = " + b[0].pos[3].toFixed(4));

    // Windows-Zeilenenden und Leerzeilen duerfen nicht stoeren
    var bCr = M._trajektorieLesen(TRAJ.replace(/\n/g, "\r\n") + "\r\n\r\n");
    pruef("CRLF und Leerzeilen stoeren nicht", bCr.length === 2, bCr.length + " Bilder");

    // --- Verpacken ---
    M.laden("6\n\nC 0 0 0\nC 1.33 0 0\nH -0.564 0.921 0\nH -0.564 -0.921 0\n" +
            "H 1.894 0.921 0\nH 1.894 -0.921 0\n");
    var id = M.molekuel().atome.map(function (a) { return a.id; });
    var zw = M._zwaenge();
    zw.length = 0;
    zw.push({ typ: "dieder", ids: [id[2], id[0], id[1], id[4]], wert: 0 });

    var sc = M._dienstScanVerpacken({ trajektorie: TRAJ, sekunden: 0.1, einheit: "Eh" },
                                 0, 0, 90);
    pruef("Scan wird verpackt", sc.punkte.length === 2 && sc.posBilder.length === 2,
          sc.punkte.length + " Punkte");
    pruef("Energien relativ zum Minimum, in kcal/mol",
          Math.abs(sc.punkte[0].E) < 1e-9 &&
          Math.abs(sc.punkte[1].E - 25.0128) < 0.01,
          sc.punkte[0].E.toFixed(4) + " / " + sc.punkte[1].E.toFixed(4));
    pruef("absolute Energie bleibt erhalten",
          Math.abs(sc.punkte[0].Eabs + 6.271260191204) < 1e-12,
          sc.punkte[0].Eabs.toFixed(8) + " Eh");
    // Der Ist-Wert wird aus der Geometrie gemessen, nicht vom Sollwert kopiert
    pruef("Ist-Wert kommt aus der Geometrie",
          Math.abs(sc.punkte[0].ist) < 0.01 && Math.abs(Math.abs(sc.punkte[1].ist) - 90) < 0.01,
          sc.punkte[0].ist.toFixed(2) + " / " + sc.punkte[1].ist.toFixed(2) + " Grad");
    pruef("die Tabelle bekommt Zeilen",
          document.querySelectorAll("#tabelle tr[data-nr]").length === 2,
          document.querySelectorAll("#tabelle tr[data-nr]").length + " Zeilen");

    // Anklicken muss die Geometrie des Bildes zeigen
    M.punktZeigen(1);
    pruef("Klick auf den zweiten Punkt zeigt dessen C=C",
          Math.abs(M.koord([id[0], id[1]]).anzeige - 1.3377) < 1e-4,
          M.koord([id[0], id[1]]).anzeige.toFixed(4) + " A");

    // CSV und Trajektorie
    pruef("CSV enthaelt beide Punkte und die absolute Energie",
          sc.alsCsv().split("\n").length >= 4 && /-6\.27126/.test(sc.alsCsv()),
          sc.alsCsv().split("\n")[2]);
    pruef("Trajektorie hat zwei Bilder",
          sc.alsTrajektorie().split("\n").filter(function (z) {
              return z.trim() === "6"; }).length === 2,
          "ok");

    // --- PM6 liefert kcal/mol, nicht Hartree ---
    // Der Unterschied ist der Faktor 627.5. Wer ihn auch auf eine MOPAC-Antwort
    // anwendet, bekommt eine Barriere, die um mehr als zwei Zehnerpotenzen
    // danebenliegt - und einer Kurve sieht man das nicht an, sie hat dieselbe
    // Form. Deshalb kommt die Einheit aus der Antwort und steht nicht im Code.
    var TRAJ_PM6 = TRAJ.replace(/energy: -6\.271260191204/, "energy: 15.708940000000")
                       .replace(/energy: -6\.231400000000/, "energy: 43.721150000000");
    var scP = M._dienstScanVerpacken(
        { trajektorie: TRAJ_PM6, sekunden: 0.1, einheit: "kcal/mol" }, 0, 0, 90);
    pruef("kcal/mol wird nicht noch einmal umgerechnet",
          Math.abs(scP.punkte[1].E - 28.01221) < 1e-4,
          "Barriere " + scP.punkte[1].E.toFixed(5) + " kcal/mol (roh 43.72115 - 15.70894)");
    pruef("die Einheit steht am Scan und im CSV",
          scP.einheit === "kcal/mol" && /E_absolut_kcal_pro_mol/.test(scP.alsCsv()),
          scP.einheit + " | " + scP.alsCsv().split("\n")[1]);
    // Vom Server kommt nur die Kurve; die Steigung rechnet die Seite selbst.
    // Bei zwei Punkten ist das die Sekante, an beiden Enden gleich.
    var sek = scP.punkte[1].E / (scP.punkte[1].ist - scP.punkte[0].ist);
    pruef("Server-Scan: dE/dq aus der Kurve, in kcal/mol/Grad",
          scP.punkte.every(function (p) { return Math.abs(p.dEdq - sek) < 1e-9; }) &&
          /dE_dq_kcal_pro_mol_pro_Grad/.test(scP.alsCsv()),
          scP.punkte[0].dEdq.toFixed(5) + " | " + scP.alsCsv().split("\n")[1]);
    pruef("Server-Scan: die Tabelle zeigt dE/dq",
          /dE\/dq \/ \(kcal\/mol\/Grad\)/.test(document.getElementById("tabelle").textContent) &&
          document.querySelector("#tabelle tr[data-nr] td:nth-child(4)").textContent !== "-",
          document.querySelector("#tabelle tr[data-nr] td:nth-child(4)").textContent);
    // Eine Kurve mit Maximum in der Mitte, als waere sie vom Server gekommen.
    pruef("Scheitel: hoeherer Punkt am Vorzeichenwechsel",
          M._scheitelSuchen([{ E: 0, dEdq: 1 }, { E: 5, dEdq: 0.2 }, { E: 4, dEdq: -2 }])
              .join() === "1");
    pruef("Scheitel: ein Minimum ist keiner",
          M._scheitelSuchen([{ E: 5, dEdq: -1 }, { E: 0, dEdq: 1 }]).length === 0);
    pruef("ohne Angabe bleibt es bei Hartree",
          Math.abs(M._dienstScanVerpacken({ trajektorie: TRAJ, sekunden: 0.1 }, 0, 0, 90)
                    .punkte[1].E - 25.0128) < 0.01,
          "Voreinstellung Eh");

    // --- Geometrie uebernehmen erhaelt die Topologie ---
    M.laden("6\n\nC 0 0 0\nC 1.33 0 0\nH -0.564 0.921 0\nH -0.564 -0.921 0\n" +
            "H 1.894 0.921 0\nH 1.894 -0.921 0\n");
    var ordVor = M.molekuel().bindungen.map(function (x) { return x.ordnung; });
    M._koordinatenUebernehmen(TRAJ);
    var ordNach = M.molekuel().bindungen.map(function (x) { return x.ordnung; });
    pruef("Geometrie uebernehmen erhaelt Bindungen und Ordnungen",
          ordNach.length === ordVor.length &&
          ordNach.every(function (o, i) { return o === ordVor[i]; }),
          "[" + ordVor.join("") + "] -> [" + ordNach.join("") + "]");

    var geworfen = false;
    try { M._koordinatenUebernehmen("3\n\nC 0 0 0\nH 1 0 0\nH 0 1 0\n"); }
    catch (e) { geworfen = /passt nicht/.test(e.message); }
    pruef("falsche Atomzahl wird abgewiesen", geworfen,
          geworfen ? "mit klarer Meldung" : "still durchgelassen");
});

// ---- Schwingungen ----
// Die Frequenzen des Kraftfelds sind keine genauen Zahlen, aber an ihnen
// haengt alles, was auch fuer xtb und PM6 gilt: die Zahl der Moden, die
// Trennung von Translation und Rotation, das Vorzeichen am Sattelpunkt, und
// dass eine abgespielte Schwingung das Molekuel nicht veraendert.
// dE/dq beim Winkel: intern rechnet der Optimierer mit cos(theta), gezeigt
// wird je Grad. Gegen die Steigung der Kurve geprueft.
block("dE/dq beim Winkelscan", function () {
    var FEIN = 1e-4;
    M.laden("3\n\nO 0 0 0.117\nH 0 0.757 -0.469\nH 0 -0.757 -0.469\n");
    M.optimiere();
    var id = M.molekuel().atome.map(function (a) { return a.id; });
    var sc = M.scan([{ typ: "winkel", ids: [id[1], id[0], id[2]], wert: 90 }], 0, 90, 130, 9, FEIN);
    var fd = M._steigungAusKurve("winkel", sc.punkte.map(function (p) { return p.ist; }),
                                 sc.punkte.map(function (p) { return p.E; }));
    var groesste = 0, abw = 0;
    sc.punkte.forEach(function (p, n) {
        groesste = Math.max(groesste, Math.abs(p.dEdq));
        if (n > 0 && n < sc.punkte.length - 1) abw = Math.max(abw, Math.abs(fd[n] - p.dEdq));
    });
    pruef("Winkel: dE/dq je Grad stimmt mit der Kurve", groesste > 0 && abw / groesste < 0.05,
          "groesste Abweichung " + (100 * abw / groesste).toFixed(2) + " %, Groesstwert " +
          groesste.toFixed(3) + " kcal/mol/Grad");
    pruef("Winkel: Vorzeichen vom Minimum weg richtig",
          sc.punkte[0].dEdq < 0 && sc.punkte[sc.punkte.length - 1].dEdq > 0,
          sc.punkte[0].dEdq.toFixed(3) + " ... " + sc.punkte[sc.punkte.length - 1].dEdq.toFixed(3));
});

// Ausgabe: die 3D-Ansicht als Bild samt Symbolen, und ein Weg nach draussen
// fuer alle Exportknoepfe - Download, oder die Ablage, wenn eine gesetzt ist.
block("Ausgabe", function () {
    M.laden("3\n\nO 0 0 0.117\nH 0 0.757 -0.469\nH 0 -0.757 -0.469\n");
    var schalter = document.getElementById("symbole");
    function bildDaten() {
        var c = M._ansichtAlsLeinwand();
        return { c: c, d: c.getContext("2d").getImageData(0, 0, c.width, c.height).data };
    }
    schalter.checked = true; M._symboleZeichnen();
    var mit = bildDaten();
    var gl = document.querySelector("#ansicht canvas");
    pruef("Bild hat die Pixelgroesse der Ansicht",
          mit.c.width === gl.width && mit.c.height === gl.height, mit.c.width + "x" + mit.c.height);
    // Hintergrund e8ecf0; das Molekuel muss davon abweichen.
    var anders = 0;
    for (var i = 0; i < mit.d.length; i += 4) {
        if (Math.abs(mit.d[i] - 0xe8) + Math.abs(mit.d[i+1] - 0xec) + Math.abs(mit.d[i+2] - 0xf0) > 30) anders++;
    }
    pruef("das Molekuel ist im Bild", anders > 500, anders + " Pixel weichen vom Hintergrund ab");
    schalter.checked = false; M._symboleZeichnen();
    var ohne = bildDaten();
    var unterschied = 0;
    for (i = 0; i < mit.d.length; i += 4) if (mit.d[i] !== ohne.d[i]) unterschied++;
    pruef("die Symbole kommen mit ins Bild", unterschied > 50, unterschied + " Pixel anders");
    schalter.checked = true; M._symboleZeichnen();

    var abgelegt = [];
    M._ablageSetzen(function (name, blob) { abgelegt.push([name, blob.size]); return Promise.resolve(); });
    document.getElementById("btnXyz").click();
    pruef("mit Ablage geht XYZ speichern dorthin, nicht in den Download",
          abgelegt.length === 1 && /\.xyz$/.test(abgelegt[0][0]) && abgelegt[0][1] > 20,
          JSON.stringify(abgelegt));
    M._ablageSetzen(null);
});

// Elementsymbole im Bild: ein Knoten je Atom, mit dem Schalter weg, und sie
// folgen den Netzen - also auch einer Schwingung, die die Atome nicht anfasst.
block("Elementsymbole", function () {
    var schalter = document.getElementById("symbole");
    function sichtbare() {
        return Array.prototype.filter.call(document.querySelectorAll("#symbolEbene .sym"),
            function (d) { return d.style.display !== "none"; });
    }
    M.laden("3\n\nO 0 0 0.117\nH 0 0.757 -0.469\nH 0 -0.757 -0.469\n");
    schalter.checked = true;
    M._symboleZeichnen();
    var s = sichtbare();
    pruef("ein Symbol je Atom, voreingestellt an",
          s.length === 3 && s.map(function (d) { return d.textContent; }).sort().join() === "H,H,O",
          s.map(function (d) { return d.textContent; }).join(" "));
    M.laden("5\n\nC 0 0 0\nH 0.63 0.63 0.63\nH -0.63 -0.63 0.63\nH -0.63 0.63 -0.63\nH 0.63 -0.63 -0.63\n");
    M._symboleZeichnen();
    s = sichtbare();
    pruef("nach dem Laden stimmen Zahl und Text",
          s.length === 5 && s.filter(function (d) { return d.textContent === "C"; }).length === 1,
          s.length + " sichtbar");
    schalter.checked = false;
    M._symboleZeichnen();
    pruef("ausgeschaltet ist keines zu sehen", sichtbare().length === 0);
    schalter.checked = true;
    M._symboleZeichnen();
    pruef("wieder eingeschaltet alle fuenf", sichtbare().length === 5);
});

// Bindungen nach Abstand: durchgezogen bis 1.5 r0, gestrichelt bis 2 r0,
// darueber unsichtbar - die Bindung selbst bleibt dabei bestehen.
block("Bindungsdarstellung nach Abstand", function () {
    M.laden("2\n\nH 0 0 0\nH 0.74 0 0\n");
    var bild = M._bindungsBild();
    var r0 = bild.length ? bild[0].r0 : NaN;
    pruef("H2 hat eine Bindung mit plausiblem r0", bild.length === 1 && r0 > 0.6 && r0 < 0.8,
          "r0 = " + r0);
    function strecken(faktor) {
        var at = M.molekuel().atome;
        at[0].x = 0; at[0].y = 0; at[0].z = 0;
        at[1].x = faktor * r0; at[1].y = 0; at[1].z = 0;
        M._positionenAktualisieren();
        return M._bindungsBild()[0];
    }
    var b = strecken(1.0);
    pruef("am Gleichgewicht durchgezogen", b.art === "voll" && b.voll === 2 && b.strich === 0,
          JSON.stringify(b));
    b = strecken(1.4);
    pruef("bei 1.4 r0 noch durchgezogen", b.art === "voll" && b.voll > 0 && b.strich === 0,
          JSON.stringify(b));
    b = strecken(1.7);
    pruef("bei 1.7 r0 gestrichelt", b.art === "strich" && b.voll === 0 && b.strich === 6,
          JSON.stringify(b));
    b = strecken(2.2);
    pruef("bei 2.2 r0 nicht zu sehen, aber noch vorhanden",
          b.art === "weg" && b.voll === 0 && b.strich === 0 && M.molekuel().bindungen.length === 1,
          JSON.stringify(b));

    // Die Schwingung und das Blaettern bewegen nur die Netze. Auch dann muss
    // die Darstellung folgen, ohne dass die Atome sich bewegen.
    strecken(1.0);
    M._netzeSetzen([0, 0, 0, 1.8 * r0, 0, 0]);
    b = M._bindungsBild()[0];
    pruef("nur die Netze gestreckt: gestrichelt, Atome unberuehrt",
          b.art === "strich" && Math.abs(M.molekuel().atome[1].x - r0) < 1e-9, JSON.stringify(b));
    M._positionenAktualisieren();
    pruef("zurueck auf die Atome: wieder durchgezogen", M._bindungsBild()[0].art === "voll");
});

block("Schwingungen", function () {
    pruef("Atommassen fuer alle 118 Elemente",
          Math.abs(M._masse(1) - 1.008) < 1e-9 && M._masse(118) === 294 &&
          Math.abs(M._masse(6) - 12.011) < 1e-9, "H, C, Og");

    function impuls(s) {
        // Summe m_i d_i - muss fuer jede Schwingung verschwinden, sonst
        // steckt Translation darin.
        var A = M.molekuel().atome, p = [0, 0, 0];
        A.forEach(function (a, i) {
            for (var k = 0; k < 3; k++) p[k] += M._masse(a.el) * s.mode[3*i + k];
        });
        return Math.hypot(p[0], p[1], p[2]);
    }

    M.laden("1\n\nO 0 0 0\n");
    M.absaettigen();
    M.optimiere();
    var S = M.frequenzen();
    var f = S.liste.map(function (x) { return x.freq; });
    pruef("Wasser: 3N-6 = 3 Schwingungen, alle reell",
          f.length === 3 && f[0] > 0, f.map(function (x) { return x.toFixed(0); }).join(", ") + " cm-1");
    pruef("Wasser: Biegung unter den Streckschwingungen",
          f[0] > 900 && f[0] < 2500 && f[1] > 2500, f[0].toFixed(0) + " < " + f[1].toFixed(0));
    var schlimm = Math.max.apply(null, S.liste.map(impuls));
    pruef("Wasser: keine Translation in den Moden", schlimm < 1e-6, "Impuls " + schlimm.toExponential(1));
    pruef("Wasser: keine Hinweise am Minimum", !S.hinweise.length, S.hinweise.join(" "));
    pruef("Wasser: Gradient unter der Schwelle des Optimierers",
          S.gradient[0] < S.gradient[1] && S.gradient[1] === 0.05,
          S.gradient[0].toExponential(1) + " < " + S.gradient[1]);
    pruef("Wasser: Nullpunktsenergie = 1/2 Summe h nu",
          Math.abs(S.thermo.nullpunkt - 0.5 * 2.859144e-3 * (f[0] + f[1] + f[2])) < 1e-9,
          S.thermo.nullpunkt.toFixed(2) + " kcal/mol");
    pruef("Schublade zeigt das Spektrum",
          document.getElementById("schwingFelder").style.display === "flex" &&
          document.querySelectorAll("#tabelle tr[data-nr]").length === 3 &&
          /Schwingungen/.test(document.getElementById("schubladeTitel").textContent),
          document.getElementById("schubladeTitel").textContent);

    // Abspielen bewegt die Netze, nie die Atome.
    var vorher = M.xyz();
    var A0 = M.molekuel().atome.map(function (a) { return [a.x, a.y, a.z]; });
    pruef("Schwingung waehlen", M._modeWaehlen(0) === true);
    M._schwingTakt(performance.now() + 1100 / 4 - 0.001);   // Viertelperiode: volle Auslenkung
    var netz = M._netzLage(1), a1 = M.molekuel().atome[1];
    var ausl = Math.hypot(netz.x - a1.x, netz.y - a1.y, netz.z - a1.z);
    pruef("beim Abspielen sind die Netze ausgelenkt", ausl > 0.05, ausl.toFixed(3) + " A");
    pruef("... das Molekuel selbst nicht", M.xyz() === vorher);
    M._schwingAnhalten();
    netz = M._netzLage(1);
    pruef("Anhalten setzt die Netze zurueck",
          netz.x === a1.x && netz.y === a1.y && netz.z === a1.z);
    var traj = M._schwingungAlsXyz(0).split("\n").filter(function (z) { return z === "3"; }).length;
    pruef("Schwingung als Mehrbild-XYZ", traj === 20, traj + " Bilder");
    pruef("Export veraendert nichts",
          M.molekuel().atome.every(function (a, i) {
              return a.x === A0[i][0] && a.y === A0[i][1] && a.z === A0[i][2]; }));

    // Mit offener Schublade und allen Abschnitten der Seitenleiste darf sich
    // nichts ueberdecken. Frueher hielt die Leinwand die Ansicht auf ihrer
    // alten Hoehe, und #mitte schob sich unter die Schublade.
    var offen = Array.prototype.map.call(document.querySelectorAll("#seitenleiste details"),
                                         function (d) { var o = d.open; d.open = true; return o; });
    var bereiche = ["werkzeugleiste", "ansicht", "seitenleiste", "schublade", "statuszeile"];
    var ueber = [];
    bereiche.forEach(function (x, i) { bereiche.slice(i + 1).forEach(function (y) {
        var A = document.getElementById(x).getBoundingClientRect();
        var B = document.getElementById(y).getBoundingClientRect();
        var h = Math.min(A.bottom, B.bottom) - Math.max(A.top, B.top);
        var w = Math.min(A.right, B.right) - Math.max(A.left, B.left);
        if (h > 0.5 && w > 0.5) ueber.push(x + "/" + y + " " + h.toFixed(0) + " px");
    }); });
    pruef("nichts ueberdeckt sich (Fenster " + innerWidth + "x" + innerHeight + ")",
          !ueber.length, ueber.join(", "));
    Array.prototype.forEach.call(document.querySelectorAll("#seitenleiste details"),
                                 function (d, i) { d.open = offen[i]; });

    M._merken();
    pruef("jede Bearbeitung verwirft die Schwingungen", M._schwingungen() === null &&
          document.getElementById("schwingFelder").style.display === "none");

    // Ein einziger Optimierungsschritt weniger als bis zur Konvergenz: das
    // muss den Hinweis ausloesen - sonst stimmte die Schwelle nur zufaellig.
    M.laden("1\n\nO 0 0 0\n");
    M.absaettigen();
    var r = M.optimiere(5);
    S = M.frequenzen();
    pruef("nicht konvergiert: Hinweis kommt", !r.konvergiert && S.hinweise.length === 1,
          "nach 5 Schritten maxKraft " + r.maxKraft.toFixed(2));

    // Gestreckt: 3N-5. Nicht optimiert - das Kraftfeld biegt CO2 sonst
    // womoeglich, und dann sind 3 Schwingungen richtig.
    M.laden("3\n\nO 0 0 -1.20\nC 0 0 0\nO 0 0 1.20\n");
    S = M.frequenzen();
    pruef("CO2 (gestreckt): 3N-5 = 4 Schwingungen", S.liste.length === 4,
          S.liste.map(function (x) { return x.freq.toFixed(0); }).join(", ") +
          ", Winkel " + M.messen(0, 1, 2).toFixed(1));
    M.optimiere();
    sag("     (CO2 nach Kraftfeldoptimierung: Winkel " + M.messen(0, 1, 2).toFixed(1) +
        " Grad, " + M.frequenzen().liste.length + " Schwingungen)");

    // Ethan: am Minimum keine imaginaere Frequenz, ekliptisch genau eine.
    M.laden("2\n\nC 0 0 0\nC 1.6 0 0\n");
    M.absaettigen();
    M.optimiere();
    S = M.frequenzen();
    f = S.liste.map(function (x) { return x.freq; });
    pruef("Ethan gestaffelt: 18 Schwingungen, keine imaginaer",
          f.length === 18 && f[0] > 0, "weichste " + f[0].toFixed(0) + " cm-1");
    var A = M.molekuel().atome;
    var ids = [A[2].id, A[0].id, A[1].id, A[5].id];
    M.zwangOptimiere([{ typ: "dieder", ids: ids, wert: 0 }], 20000);
    S = M.frequenzen();
    f = S.liste.map(function (x) { return x.freq; });
    var imag = f.filter(function (x) { return x < 0; }).length;
    pruef("Ethan ekliptisch: genau eine imaginaere Frequenz", imag === 1,
          "weichste " + f[0].toFixed(0) + " cm-1");
    pruef("... und die Info nennt den Sattelpunkt",
          /Sattelpunkt erster Ordnung/.test(document.getElementById("schwingInfo").textContent));
    pruef("... imaginaer in der Tabelle markiert",
          document.querySelectorAll("#tabelle td.imag").length === 1);
    // Torsion: die imaginaere Mode bewegt nur Wasserstoffe nennenswert.
    var m0 = S.liste[0].mode, cBew = Math.max(Math.hypot(m0[0], m0[1], m0[2]), Math.hypot(m0[3], m0[4], m0[5]));
    pruef("... und ist die Torsion (Kohlenstoffe bleiben fast stehen)", cBew < 0.2,
          "C-Auslenkung " + cBew.toFixed(3));

    M._modeWaehlen(0);
    pruef("Auslenken-Knopf nur bei imaginaerer Frequenz",
          document.getElementById("btnAuslenken").style.display === "");
    M._entlangAuslenken();
    pruef("Auslenken verwirft die Schwingungen", M._schwingungen() === null);
    M.optimiere();
    var t = Math.abs(M.messen(2, 0, 1, 5));
    pruef("ausgelenkt und optimiert: Ethan rollt ins gestaffelte Minimum",
          Math.abs(t - 60) < 10 || Math.abs(t - 180) < 10, "Diederwinkel " + t.toFixed(1) + " Grad");
});

// ---- Schwingungen und Eigenschaften vom Server (ohne Netz) ----
block("Schwingungen vom Server", function () {
    M.laden("3\n\nO 0 0 0.117\nH 0 0.757 -0.469\nH 0 -0.757 -0.469\n");
    // Gestalt wie aus dem Rechenkern (PM6, gekuerzt)
    var J = { ok: true, methode: "pm6", einheit: "kcal/mol", energie: -61.1,
              loesungsmittel: "wasser", ir_einheit: "relativ",
              thermo: { nullpunkt: 9.26 }, gradient: [0.005, 0.05],
              schwingungen: [
                  { freq: 1334.6, ir: 17.2, mode: [[0, 0, 0.13], [0, 0.6, -0.8], [0, -0.6, -0.8]] },
                  { freq: 2526.4, ir: 100, mode: [[0, 0, -0.07], [0, 0.6, 0.5], [0, -0.6, 0.5]] },
                  { freq: 2613.3, ir: 9.9, mode: [[0, -0.07, 0], [0, 0.6, -0.5], [0, 0.6, 0.5]] }],
              dipol: [0.0, 0.0, 2.215, 2.215], ladungen: [-0.565, 0.2825, 0.2825],
              ladungsart: "Mulliken (NDDO)" };
    var S = M._dienstSchwingungen(J);
    pruef("Serverschwingungen werden uebernommen",
          S.liste.length === 3 && S.irEinheit === "relativ" && S.liste[0].mode.length === 9,
          S.quelle);
    pruef("... mit Loesungsmittel in der Quelle", /Wasser \(COSMO\)/.test(S.quelle), S.quelle);
    var info = document.getElementById("schwingInfo").textContent;
    pruef("... Nullpunktsenergie, Gradient gegen GNORM, relative Intensitaeten",
          /Nullpunktsenergie 9\.26/.test(info) && /< 0\.05/.test(info) && /relativ/.test(info),
          info.slice(0, 120));
    var geworfen = false;
    try { M._dienstSchwingungen({ schwingungen: [{ freq: 1, ir: 0, mode: [[0, 0, 1]] }] }); }
    catch (e) { geworfen = /passen nicht/.test(e.message); }
    pruef("Schwingungen zur falschen Atomzahl werden abgewiesen", geworfen);

    var E = M._eigenschaftenSetzen(J);
    pruef("Eigenschaften werden angezeigt",
          E && /2\.215 D/.test(document.getElementById("eigTabelle").textContent) &&
          /Mulliken/.test(document.getElementById("eigTabelle").textContent),
          document.getElementById("eigMarke").textContent);
    document.getElementById("eigLadungen").checked = true;
    document.getElementById("eigLadungen").dispatchEvent(new Event("change"));
    pruef("Ladungen als Etiketten im Bild",
          document.querySelectorAll("#etiketten .ladung").length === 3 &&
          document.querySelectorAll("#etiketten .ladung.neg").length === 1);
    var E2 = M._eigenschaftenSetzen({ s2: 0.999, ladungen: [0.0, 0.0], dipol: null });
    pruef("Ladungen zur falschen Atomzahl werden verworfen, <S**2> bleibt",
          E2 && E2.ladungen === null && E2.s2 === 0.999 &&
          /Spinsymmetrie gebrochen/.test(document.getElementById("eigTabelle").textContent));
    M._merken();
    pruef("jede Bearbeitung verwirft die Eigenschaften",
          M._eigenschaften() === null && document.querySelectorAll("#etiketten .ladung").length === 0);
    document.getElementById("eigLadungen").checked = false;

    // Auftragskopf: Umgebung und UHF-Singulett
    var aus = document.getElementById("rechnerArt");
    function waehle(wert) { aus.value = wert; aus.dispatchEvent(new Event("change", { bubbles: true })); }
    document.getElementById("multiplizitaet").value = "1";
    waehle("pm6");
    document.getElementById("rechnerLoesung").value = "wasser";
    document.getElementById("pm6Uhf").checked = true;
    document.getElementById("pm6Uhf").dispatchEvent(new Event("change"));
    var a = M._auftragKopf("sp");
    pruef("PM6 schickt Loesungsmittel und UHF-Singulett",
          a.loesungsmittel === "wasser" && a.uhf_singulett === true && !("biradikal" in a),
          JSON.stringify({ l: a.loesungsmittel, u: a.uhf_singulett }));
    document.getElementById("pm6Uhf").checked = false;
    document.getElementById("rechnerLoesung").value = "";
    a = M._auftragKopf("sp");
    pruef("Gasphase: kein Loesungsmittel im Auftrag", !("loesungsmittel" in a));
    waehle("kraftfeld");
});

// ---- Optimierungsverlauf vom Server (ohne Netz) ----
block("Optimierungsverlauf vom Server", function () {
    M.laden("3\n\nO 0 0 0.117\nH 0 0.757 -0.469\nH 0 -0.757 -0.469\n");
    var J = { ok: true, methode: "pm6", einheit: "kcal/mol", energie: -54.31,
              verlauf: [
                  { schritt: 1, energie: -53.58, gradient: 33.6, koord: [0, 0, 0.117, 0, 0.757, -0.469, 0, -0.757, -0.469] },
                  { schritt: 2, energie: -54.20, gradient: 8.1,  koord: [0, 0, 0.118, 0, 0.765, -0.460, 0, -0.765, -0.460] },
                  { schritt: 3, energie: -54.31, gradient: 0.01, koord: [0, 0, 0.119, 0, 0.766, -0.439, 0, -0.766, -0.439] }] };
    var v = M._dienstVerlauf(J);
    pruef("Serververlauf wird zur Kurve", v && M._kurvenPunkte() === 3, M._kurvenPunkte() + " Punkte");
    var kopf = document.querySelector("#tabelle th:last-child").textContent;
    pruef("Tabelle nennt die Gradientennorm, nicht |F|max", /Gradient/.test(kopf), kopf);
    pruef("Bildungsenthalpien stehen absolut da",
          Math.abs(v.verlauf[2].E + 54.31) < 1e-9 && /^E \//.test(v.verlauf.yText));
    M.punktZeigen(0);
    var a = M.molekuel().atome[1];
    pruef("ein Klick holt die Geometrie dieses Schritts zurueck",
          Math.abs(a.y - 0.757) < 1e-6 && Math.abs(a.z + 0.469) < 1e-6, a.y.toFixed(3) + " " + a.z.toFixed(3));

    // Hartree: relativ zum letzten Schritt, sonst stuende -7000 auf der Achse.
    J.einheit = "Eh"; J.methode = "gfn2";
    J.verlauf.forEach(function (p, i) { p.energie = -5.07 + 0.001 * (2 - i); });
    v = M._dienstVerlauf(J);
    pruef("Hartree-Verlauf relativ zum Ende in kcal/mol",
          Math.abs(v.verlauf[2].E) < 1e-9 && Math.abs(v.verlauf[0].E - 2 * 0.6275094740631) < 1e-6 &&
          /E\(Ende\)/.test(v.verlauf.yText), v.verlauf[0].E.toFixed(3));

    J.verlauf[1].koord = [0, 0, 0];
    pruef("Verlauf zur falschen Atomzahl wird verworfen", M._dienstVerlauf(J) === null);
});

// ---- Rechenzeit ----
// Nicht die Grafik, sondern das Kraftfeld: es laeuft zwoelfmal je Bild, also
// muessen zwoelf Schritte deutlich unter 16.7 ms bleiben, damit die Optimierung
// fluessig aussieht. Gebaut werden aneinandergereihte Benzolringe.
(function () {
    [3, 10].forEach(function (ringe) {
        var z = [], n = 0;
        for (var k = 0; k < ringe; k++) {
            var dx = (k % 5) * 6, dy = Math.floor(k / 5) * 6;
            for (var i = 0; i < 6; i++) {
                var w = i * Math.PI / 3;
                z.push("C " + (dx + 1.39*Math.cos(w)) + " " + (dy + 1.39*Math.sin(w)) + " 0"); n++;
                z.push("H " + (dx + 2.48*Math.cos(w)) + " " + (dy + 2.48*Math.sin(w)) + " 0"); n++;
            }
        }
        var t0 = performance.now();
        M.laden(n + "\n\n" + z.join("\n") + "\n");
        var tLaden = performance.now() - t0;
        var t1 = performance.now();
        M.optimiere(100);
        var jeSchritt = (performance.now() - t1) / 100;
        var jeBild = 12 * jeSchritt;
        pruef(n + " Atome: 12 Kraftfeldschritte unter 16.7 ms", jeBild < 16.7,
              "Laden " + tLaden.toFixed(0) + " ms, " + jeSchritt.toFixed(2) +
              " ms/Schritt, " + jeBild.toFixed(1) + " ms/Bild");
        var t2 = performance.now();
        var S = M.frequenzen();
        var tFreq = performance.now() - t2;
        pruef(n + " Atome: Frequenzen im Browser unter 5 s",
              tFreq < 5000 && S && S.liste.length === 3 * n - 6,
              tFreq.toFixed(0) + " ms, " + (S ? S.liste.length : 0) + " Schwingungen");
    });
})();

// ---- Anmeldung und eigener Ordner, gegen einen nachgebauten Dienst ----
// Asynchron (fetch, FileReader), aber fertig, lange bevor die Fingerbedienung
// unten nach 800 ms fertig() ruft.
(function () {
    var K = M._konto, R = M._rechner(), echt = window.fetch, urlVorher = R.url;
    var rufe = [], ordner = [];
    function antwort(status, obj) {
        return Promise.resolve(new Response(JSON.stringify(obj),
            { status: status, headers: { "content-type": "application/json" } }));
    }
    window.fetch = function (url, opt) {
        var a = JSON.parse((opt && opt.body) || "{}"), tok = opt && opt.headers["X-Molbau-Token"];
        rufe.push({ aktion: a.aktion, token: tok });
        switch (a.aktion) {
            case "konten_auskunft":    return antwort(200, { ok: true, konten: true });
            case "passwort_anfordern": return antwort(200, { ok: true, verschickt: true });
            case "anmelden":
                return a.passwort === "abcd-efgh-jkmn"
                    ? antwort(200, { ok: true, token: "v1.T", gueltig: 3600 })
                    : antwort(401, { ok: false, fehler: "Adresse oder Passwort stimmen nicht." });
            case "ablegen":
                if (tok !== "v1.T") return antwort(401, { ok: false, fehler: "Nicht angemeldet" });
                ordner.push({ name: a.name, groesse: atob(a.inhalt).length, zeit: 1800000000 });
                return antwort(200, { ok: true, name: a.name });
            case "liste": return antwort(200, { ok: true, dateien: ordner });
        }
        return antwort(400, { ok: false, fehler: "unbekannt" });
    };
    function feld(id, wert) { document.getElementById(id).value = wert; }
    function sichtbar(id) { return document.getElementById(id).style.display !== "none"; }
    function status() { return document.getElementById("kontoStatus").textContent; }
    function zurueck() { window.fetch = echt; R.url = urlVorher; K.abmelden(); }

    R.url = "xtb.cgi";
    R.passwort = "";
    M.laden("3\n\nO 0 0 0.117\nH 0 0.757 -0.469\nH 0 -0.757 -0.469\n");
    K.auskunft()
        .then(function (da) {
            pruef("Anmeldung: Abschnitt erscheint, wenn der Dienst Konten hat",
                  da && sichtbar("abschnittKonto"));
            feld("kontoAdresse", "jemand@evilhu-berlin.de");
            return K.anfordern();
        })
        .then(function () {
            pruef("Anmeldung: fremde Domain gar nicht erst geschickt",
                  !rufe.some(function (r) { return r.aktion === "passwort_anfordern"; }) &&
                  /hu-berlin\.de/.test(status()), status());
            feld("kontoAdresse", "Test.Person@hu-berlin.de");
            return K.anfordern();
        })
        .then(function () {
            pruef("Anmeldung: Passwort angefordert",
                  rufe.some(function (r) { return r.aktion === "passwort_anfordern"; }) &&
                  /unterwegs an test\.person@hu-berlin\.de/.test(status()), status());
            feld("kontoPasswort", "falsch");
            return K.anmelden();
        })
        .then(function () {
            pruef("Anmeldung: falsches Passwort bleibt abgemeldet",
                  !K.angemeldet() && /stimmen nicht/.test(status()), status());
            feld("kontoPasswort", "abcd-efgh-jkmn");
            return K.anmelden();
        })
        .then(function () {
            pruef("Anmeldung: angemeldet, Passwortfeld des Dienstes verschwindet",
                  K.angemeldet() && sichtbar("kontoAn") && !sichtbar("kontoAus") &&
                  !sichtbar("zeilePasswort"));
            pruef("Anmeldung: das Token ersetzt beim Rechnen das Passwort",
                  K.zugang() && K.kopf()["X-Molbau-Token"] === "v1.T" && !K.kopf()["X-Molbau-Passwort"]);
            pruef("Anmeldung: Exporte gehen in den Ordner", typeof K.ablage() === "function");
            document.getElementById("btnXyz").click();
            return new Promise(function (fertig) { setTimeout(fertig, 150); });
        })
        .then(function () {
            pruef("Ordner: XYZ speichern landet dort, mit Token",
                  ordner.length === 1 && /\.xyz$/.test(ordner[0].name) &&
                  rufe.some(function (r) { return r.aktion === "ablegen" && r.token === "v1.T"; }),
                  JSON.stringify(ordner));
            pruef("Ordner: die Liste zeigt die Datei",
                  document.querySelectorAll("#ordnerListe button[data-holen]").length === 1,
                  document.getElementById("ordnerListe").textContent.slice(0, 60));
            var h = document.getElementById("ordnerExporte");
            h.checked = false; h.dispatchEvent(new Event("change"));
            pruef("Ordner: abgehakt geht es wieder in den Download", K.ablage() === null);
            h.checked = true; h.dispatchEvent(new Event("change"));
            K.abmelden();
            pruef("Abmelden: kein Token, keine Ablage, Passwortfeld zurueck",
                  !K.angemeldet() && K.ablage() === null && sichtbar("zeilePasswort") &&
                  !K.kopf()["X-Molbau-Token"]);
            zurueck();
        })
        .catch(function (e) { pruef("Anmeldung (Ausnahme)", false, e.message); zurueck(); });
})();

// ---- Fingerbedienung ----
// Auf dem iPad liess sich kein Atom setzen. Drei Ursachen, alle hier abgedeckt:
// die Zugschwelle war auf Mauswerte gestellt, pointercancel wurde nicht
// beantwortet, und Zoomen war ohne Mausrad ueberhaupt nicht moeglich.
(function () {
    var leinwand = M._leinwand();
    var r = leinwand.getBoundingClientRect();
    var mx = r.left + r.width / 2, my = r.top + r.height / 2;

    function tipp(art, x, y, id, typ) {
        leinwand.dispatchEvent(new PointerEvent(art, {
            clientX: x, clientY: y, pointerId: id || 1, bubbles: true, button: 0,
            pointerType: typ || "touch"
        }));
    }
    function anzahl() { return M.molekuel().atome.length; }
    function leeren() { document.getElementById("btnLeeren").click(); }

    document.getElementById("wkzZeichnen").click();
    document.getElementById("autoH").checked = false;
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "c", bubbles: true }));

    // Antippen mit dem ueblichen Fingerwackeln muss ein Atom setzen.
    leeren();
    tipp("pointerdown", mx, my);
    tipp("pointermove", mx + 6, my + 4);      // 10 px - mit der alten Schwelle
    tipp("pointerup",   mx + 6, my + 4);      // von 4 px galt das als Ziehen
    pruef("Antippen mit 10 px Wackeln setzt ein Atom", anzahl() === 1,
          anzahl() + " Atome");

    // Mit der Maus bleiben dieselben 10 px ein Ziehen - die Schwelle wurde
    // nicht global aufgeweicht, sondern haengt am Zeigertyp.
    leeren();
    tipp("pointerdown", mx, my, 1, "mouse");
    tipp("pointermove", mx + 6, my + 4, 1, "mouse");
    tipp("pointerup",   mx + 6, my + 4, 1, "mouse");
    pruef("mit der Maus bleiben 10 px ein Ziehen", anzahl() === 0,
          anzahl() + " Atome");

    // pointercancel darf die Flaeche nicht lahmlegen.
    leeren();
    tipp("pointerdown", mx, my);
    leinwand.dispatchEvent(new PointerEvent("pointercancel", {
        clientX: mx, clientY: my, pointerId: 1, bubbles: true, pointerType: "touch" }));
    tipp("pointerdown", mx, my);
    tipp("pointerup",   mx, my);
    pruef("nach pointercancel reagiert die Flaeche weiter", anzahl() === 1,
          anzahl() + " Atome");

    // Kneifen zoomt und darf dabei nichts setzen.
    leeren();
    tipp("pointerdown", mx, my);
    var vorher = anzahl(), dVorher = M._abstand();
    tipp("pointerdown", mx + 100, my, 2);     // zweiter Finger
    tipp("pointermove", mx - 100, my, 1);     // auseinander -> heranzoomen
    tipp("pointermove", mx + 300, my, 2);
    tipp("pointerup",   mx - 100, my, 1);
    tipp("pointerup",   mx + 300, my, 2);
    var dNachher = M._abstand();
    pruef("Kneifen zoomt", dNachher < dVorher * 0.9,
          "Abstand " + dVorher.toFixed(1) + " -> " + dNachher.toFixed(1));
    pruef("Kneifen setzt kein Atom", anzahl() === vorher,
          anzahl() + " Atome");

    // Nach dem Kneifen muss ein einzelnes Tippen wieder wirken.
    var nachKneifen = anzahl();
    tipp("pointerdown", mx + 60, my + 60);
    tipp("pointerup",   mx + 60, my + 60);
    pruef("nach dem Kneifen wirkt Tippen wieder", anzahl() === nachKneifen + 1,
          anzahl() + " Atome");
})();

function fertig() {
    // Szene leeren, bevor die Seite fuer den Rest des Zeitbudgets weiterlaeuft.
    // Kopfloses Chrome rendert mit SwiftShader in Software; 120 Atome kosten
    // dort pro Bild so viel, dass der Lauf ins Zeitlimit rennt, obwohl die
    // Pruefungen laengst durch sind.
    try { document.getElementById("btnLeeren").click(); } catch (e) {}
    var pre = document.createElement("pre");
    pre.id = "testergebnis";
    pre.textContent = "\n" + aus.join("\n") + "\n";
    document.body.appendChild(pre);
    document.title = "FERTIG";
}

// Langes Druecken braucht echte Zeit, laeuft deshalb als Letztes und meldet
// das Gesamtergebnis erst, wenn es durch ist.
(function () {
    var leinwand = M._leinwand();
    var r = leinwand.getBoundingClientRect();
    var mx = r.left + r.width / 2, my = r.top + r.height / 2;
    function tipp(art, x, y) {
        leinwand.dispatchEvent(new PointerEvent(art, {
            clientX: x, clientY: y, pointerId: 1, bubbles: true, button: 0,
            pointerType: "touch" }));
    }

    document.getElementById("btnLeeren").click();
    document.getElementById("autoH").checked = true;
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "c", bubbles: true }));
    tipp("pointerdown", mx, my); tipp("pointerup", mx, my);   // Methan
    var vorher = M.molekuel().atome.length;

    var p = M._schirm(0);
    tipp("pointerdown", p.x, p.y);            // liegen lassen
    setTimeout(function () {
        var nachDruck = M.molekuel().atome.length;
        tipp("pointerup", p.x, p.y);          // Loslassen darf nichts mehr tun
        var amEnde = M.molekuel().atome.length;
        pruef("langes Druecken loescht samt Wasserstoffen",
              vorher === 5 && nachDruck === 0 && amEnde === 0,
              "CH4 hatte " + vorher + ", nach dem Druecken " + nachDruck +
              ", nach dem Loslassen " + amEnde);
        fertig();
    }, 800);
})();

// Schliesst die Huelle, die test/testlauf.py um diese Datei legt.
})();
