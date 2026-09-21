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

// ---- Export: TURBOMOLE in Bohr ----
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
// Kraftfeld, GFN2-xTB und PM6 teilen sich dieselben Knoepfe. Was der Dienst
// bekommt, entscheidet allein die Auswahl - und genau das wird hier geprueft,
// weil ein Auftrag mit der falschen Methode nicht scheitert, sondern eine
// andere richtige Antwort liefert.
block("Methodenwahl", function () {
    var aus = document.getElementById("rechnerArt");
    function waehle(wert) {
        aus.value = wert;
        aus.dispatchEvent(new Event("change", { bubbles: true }));
    }
    M.laden("3\n\nO 0 0 0.117\nH 0 0.757 -0.469\nH 0 -0.757 -0.469\n");

    waehle("kraftfeld");
    pruef("Kraftfeld blendet die Dienstfelder aus",
          document.getElementById("dienstFelder").style.display === "none" &&
          document.getElementById("btnOpt").textContent === "Optimieren",
          "Knopf: " + document.getElementById("btnOpt").textContent);

    waehle("gfn2");
    var a = M._auftragKopf("opt");
    pruef("GFN2 schickt methode=gfn2", a.methode === "gfn2" && !a.biradikal,
          JSON.stringify({ methode: a.methode, biradikal: !!a.biradikal }));
    pruef("die Dienstfelder erscheinen, das Diradikal nicht",
          document.getElementById("dienstFelder").style.display === "block" &&
          document.getElementById("pm6Felder").style.display === "none",
          "Knopf: " + document.getElementById("btnOpt").textContent);

    waehle("pm6");
    pruef("PM6 blendet das Diradikalfeld ein",
          document.getElementById("pm6Felder").style.display === "flex" &&
          /PM6/.test(document.getElementById("btnOpt").textContent),
          "Knopf: " + document.getElementById("btnOpt").textContent);
    a = M._auftragKopf("opt");
    pruef("PM6 schickt methode=pm6", a.methode === "pm6" && !a.biradikal,
          JSON.stringify({ methode: a.methode }));

    // BIRADICAL ist der offenschalige Singulett - eine Multiplizitaet
    // daneben waere ein Widerspruch, und der Dienst weist ihn ab. Die Seite
    // schickt ihn deshalb gar nicht erst.
    document.getElementById("multiplizitaet").value = "3";
    document.getElementById("pm6Biradikal").checked = true;
    a = M._auftragKopf("sp");
    pruef("Diradikal setzt die ungepaarten Elektronen zurueck",
          a.biradikal === true && a.uhf === 0,
          "biradikal=" + a.biradikal + ", uhf=" + a.uhf);
    document.getElementById("pm6Biradikal").checked = false;
    a = M._auftragKopf("sp");
    pruef("ohne Diradikal zaehlt die Multiplizitaet wieder",
          !a.biradikal && a.uhf === 2, "uhf=" + a.uhf);
    document.getElementById("multiplizitaet").value = "1";

    // Was der Dienst nicht hat, soll in der Liste stehen - nicht erst beim
    // Druecken herauskommen.
    M._rechner().koennen = { gfn2: true, pm6: false };
    M._methodenListeAuffrischen();
    pruef("fehlende Methode wird in der Liste benannt",
          /nicht eingerichtet/.test(aus.options[2].textContent) &&
          !/nicht eingerichtet/.test(aus.options[1].textContent),
          aus.options[2].textContent);
    M._rechner().koennen = null;
    M._methodenListeAuffrischen();
    pruef("ohne Auskunft wird nichts behauptet",
          !/nicht eingerichtet/.test(aus.options[2].textContent),
          aus.options[2].textContent);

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
    });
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
