# Notes — how the endpoints were discovered

The Lau Haizeetara DSpace instance has no public REST API, but the periodical
viewer uses three undocumented JSON endpoints. They were found by reading the
viewer's JavaScript:

```
https://liburutegibiltegi.bizkaia.eus/static/js/visorPublicacionesPeriodicas/visorPublicacionesPeriodicasItem.js
```

The relevant pieces:

```javascript
// stage 1: date index
jquic.ajax({
  url: configContextPath + "/json/visorpublicacionesperiodicas/"
       + configItemHandle + "/" + configItemIdentifier,
  // ...
}).done(function (data) {
  availableDates = data;  // ["YYYY-MM-DD", ...]
});

// stage 2: year listing (named "date" in the function but always passed a 4-char year)
function generateNewHTMLCode(date) {
  jquic.ajax({
    url: configContextPath + "/json/visorpublicacionesperiodicas/"
         + configItemHandle + "/" + configItemIdentifier + "/" + date,
    // ...
  }).done(function (data) {
    jquic.each(data, function (i, l) {
      var bID = l[0];          // bitstream id
      var bName = l[1];        // filename
      var bUrl = configContextPath + "/bitstream/id/" + bID + "/" + bName;
      // ...
    });
  });
}
```

Key gotchas worth knowing:

1. The function is named `generateNewHTMLCode(date)` but `date` is actually a
   year. It's only called with `availableDates[0].substring(0, 4)` and
   `year` from the datepicker's `onChangeMonthYear` callback.

2. The date index returns *duplicates* — one entry per file, not per date.
   Year-end issues are often split into PRIMERA/SEGUNDA/TERCERA PARTE
   supplements, so a single date can appear up to 14 times.

3. Hitting the year endpoint with a date instead of a year (e.g.
   `1994-02-03` instead of `1994`) returns `[]` rather than 404. This caused
   an early false positive in the discovery code.

4. The five periodicals' bibliographic control numbers were scraped from the
   public handle pages:

   | handle | control | label |
   |--------|---------|-------|
   | 82553 | b11347120 | 1834-1977 |
   | 82554 | b11347223 | 1977-1985 |
   | 82555 | b11347284 | 1985-1987 |
   | 82556 | b11347351 | 1987-1994 |
   | 82557 | b11347478 | 1994-2009 |
