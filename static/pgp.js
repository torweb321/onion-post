(function(){
  var app = document.getElementById("pgp-app");
  if(!app) return;
  var PGU = app.dataset.user || "";
  var PGC = app.dataset.csrf || "";
  var L = JSON.parse(app.dataset.l || "{}");
  var mst = function(t){
    var e = document.getElementById("pgp-msg");
    if(e) e.textContent = t;
  };
  var gen = document.getElementById("genkey");
  if(gen) gen.addEventListener("click", async function(){
    if(!window.openpgp){ alert(L.lib); return; }
    var pass = prompt(L.pass);
    if(pass === null) return;
    if(!pass){ alert(L.needpass); return; }
    try {
      mst(L.gen);
      var kp = await window.openpgp.generateKey({
        type: "ecc", curve: "curve25519", userIDs: [{name: PGU}],
        passphrase: pass, format: "armored"
      });
      localStorage.setItem("pgp_priv_" + PGU, kp.privateKey);
      var r = await fetch("/pgp", {
        method: "POST",
        headers: {"Content-Type": "application/x-www-form-urlencoded"},
        body: new URLSearchParams({c: PGC, pubkey: kp.publicKey})
      });
      if(!r.ok){
        mst(L.pubfail + r.status);
        alert(L.pubfail + r.status);
        return;
      }
      mst(L.ok);
      alert(L.ok);
      location.reload();
    } catch(e) {
      mst(L.fail + e);
      alert(L.fail + e);
    }
  });
  var exp = document.getElementById("expriv");
  if(exp) exp.addEventListener("click", function(){
    var k = localStorage.getItem("pgp_priv_" + PGU);
    if(!k){ alert(L.nokey); return; }
    var b = new Blob([k], {type: "application/pgp-keys"});
    var a = document.createElement("a");
    a.href = URL.createObjectURL(b);
    a.download = "onionpost-" + PGU + "-private.asc";
    a.click();
  });
  var imp = document.getElementById("impriv");
  if(imp) imp.addEventListener("click", function(){
    var f = document.getElementById("privfile").files[0];
    if(!f){ alert(L.pick); return; }
    var fr = new FileReader();
    fr.onload = async function(){
      try {
        await openpgp.readPrivateKey({armoredKey: fr.result});
        localStorage.setItem("pgp_priv_" + PGU, fr.result);
        alert(L.imported);
      } catch(e) {
        alert(L.badkey + e);
      }
    };
    fr.readAsText(f);
  });
})();
