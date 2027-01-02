(function(){
  var el = document.getElementById("msg-body");
  if(!el || el.dataset.enc !== "1") return;
  var L = {
    nokey: el.dataset.nokey || "",
    pass: el.dataset.pass || "",
    fail: el.dataset.fail || ""
  };
  var priv = localStorage.getItem("pgp_priv_" + el.dataset.user);
  if(!priv){ el.textContent = L.nokey; return; }
  (async function(){
    try {
      var key = await openpgp.readPrivateKey({armoredKey: priv});
      if(key.isDecrypted && !key.isDecrypted()){
        var p = prompt(L.pass);
        if(p === null) return;
        key = await openpgp.decryptKey({privateKey: key, passphrase: p});
      }
      var msg = await openpgp.readMessage({armoredMessage: el.textContent});
      var res = await openpgp.decrypt({message: msg, decryptionKeys: key, format: "utf8"});
      el.textContent = res.data;
    } catch(err) {
      el.textContent = L.fail + err;
    }
  })();
})();
