// Lädt die passende Fassung. Diese Datei muss auch altes Safari verstehen (nur ES5).
// findLast gibt es seit Safari 15.4, dann ist auch alles andere da, was app.js braucht.
(function () {
  var head = document.head;
  var script = document.createElement("script");
  if ("findLast" in Array.prototype) {
    script.type = "module";
    script.src = "static/app.js";
  } else {
    var link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = "static/legacy.css";
    head.appendChild(link);
    script.src = "static/legacy.js";
  }
  head.appendChild(script);
})();
