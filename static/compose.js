(function(){
  var f = document.querySelector('form[action="/send"]');
  if(!f) return;
  var L = {
    nopgp: f.dataset.pgpNopgp || "",
    nopeer: f.dataset.pgpNopeer || "",
    unreach: f.dataset.pgpUnreach || "",
    fail: f.dataset.pgpFail || ""
  };
  f.addEventListener("submit", async function(ev){
    var chk = document.getElementById("pgp-enc");
    if(!chk || !chk.checked || f.dataset.done === "1") return;
    ev.preventDefault();
    var to = f.querySelector('[name="to"]').value.trim().toLowerCase();
    var b = f.querySelector('[name="b"]');
    var e = f.querySelector('[name="enc"]');
    function finish(){
      f.dataset.done = "1";
      var act = document.createElement("input");
      act.type = "hidden";
      act.name = "act";
      act.value = "send";
      f.appendChild(act);
      f.submit();
    }
    if(/-----BEGIN PGP MESSAGE-----/.test(b.value) && /-----END PGP MESSAGE-----/.test(b.value)){
      e.value = "1";
      finish();
      return;
    }
    try {
      var r = await fetch("/pgp/key/" + encodeURIComponent(to));
      if(!r.ok){
        var m = L.nopgp;
        try {
          var j = await r.json();
          if(j.error === "unknown peer") m = L.nopeer;
          else if(j.error === "peer unreachable") m = L.unreach;
        } catch(_) {}
        alert(m);
        return;
      }
      var j = await r.json();
      var pk = await openpgp.readKey({armoredKey: j.pubkey});
      var msg = await openpgp.createMessage({text: b.value});
      var armored = await openpgp.encrypt({message: msg, encryptionKeys: pk});
      b.value = armored;
      e.value = "1";
      finish();
    } catch(err) {
      alert(L.fail + err);
    }
  });
})();
