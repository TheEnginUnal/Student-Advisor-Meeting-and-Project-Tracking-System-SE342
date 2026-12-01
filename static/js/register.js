// Kayıt sayfası: kurum seçilince e-posta ipucunu ve kurum renklerini anında günceller.
// Asıl denetim sunucuda yapılır (apps/accounts/institutions.py); bu yalnızca kullanıcıya yardımdır.
(function () {
  const dataEl = document.getElementById("institutions-data");
  const select = document.getElementById("id_institution");
  const hint = document.getElementById("email-hint");
  if (!dataEl || !select) return;

  const institutions = JSON.parse(dataEl.textContent);
  const brand = document.getElementById("brand-institution");
  const defaultBrand = brand ? brand.textContent : "";
  const root = document.documentElement;
  const defaults = ["--primary", "--primary-dark", "--accent", "--on-primary"].map((v) =>
    getComputedStyle(root).getPropertyValue(v)
  );

  function apply() {
    const inst = institutions.find((i) => i.code === select.value);
    if (!inst) {
      ["--primary", "--primary-dark", "--accent", "--on-primary"].forEach((v, i) =>
        root.style.setProperty(v, defaults[i])
      );
      if (hint) hint.textContent = "";
      if (brand) brand.textContent = defaultBrand;
      return;
    }
    root.style.setProperty("--primary", inst.primary);
    root.style.setProperty("--primary-dark", inst.primary_dark);
    root.style.setProperty("--accent", inst.accent);
    root.style.setProperty("--on-primary", inst.on_primary);
    if (hint) hint.textContent = "E-posta adresiniz " + inst.domains.map((d) => "@" + d).join(" veya ") + " ile bitmelidir.";
    if (brand) brand.textContent = select.options[select.selectedIndex].text;
  }

  select.addEventListener("change", apply);
  apply();
})();
