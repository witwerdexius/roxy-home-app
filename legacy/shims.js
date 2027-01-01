// Was altem Safari im Browser fehlt. Sprachfunktionen ergänzt Babel mit core-js von selbst.
import "core-js/actual/dom-collections/for-each.js";
import "core-js/actual/dom-collections/iterator.js";
import "core-js/actual/promise/index.js";
import "core-js/actual/url/index.js";
import "whatwg-fetch";

function nodes(items) {
  var fragment = document.createDocumentFragment();
  for (var i = 0; i < items.length; i++) {
    fragment.appendChild(items[i] instanceof Node ? items[i] : document.createTextNode(String(items[i])));
  }
  return fragment;
}

var proto = Element.prototype;
if (!proto.append) proto.append = function () { this.appendChild(nodes(arguments)); };
if (!proto.replaceChildren) {
  proto.replaceChildren = function () {
    while (this.firstChild) this.removeChild(this.firstChild);
    this.appendChild(nodes(arguments));
  };
}
if (!proto.scrollTo) proto.scrollTo = function (options) { this.scrollTop = options.top; };

// Größe regelmäßig vergleichen reicht für eine Kurve.
if (!window.ResizeObserver) {
  window.ResizeObserver = function (callback) {
    var timer;
    var last = "";
    this.observe = function (element) {
      function check() {
        var size = element.clientWidth + "x" + element.clientHeight;
        if (size !== last) { last = size; callback(); }
      }
      timer = setInterval(check, 300);
      setTimeout(check, 0);
    };
    this.disconnect = function () { clearInterval(timer); };
  };
}

// Finger als Pointer-Ereignisse weitergeben.
if (!window.PointerEvent) {
  var forward = function (from, to) {
    document.addEventListener(from, function (event) {
      var touch = event.changedTouches[0];
      var copy = document.createEvent("Event");
      copy.initEvent(to, true, false);
      copy.clientX = touch.clientX;
      copy.clientY = touch.clientY;
      event.target.dispatchEvent(copy);
    }, false);
  };
  forward("touchstart", "pointerdown");
  forward("touchmove", "pointermove");
  forward("touchend", "pointercancel");
  forward("touchcancel", "pointercancel");
}
