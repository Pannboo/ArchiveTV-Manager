"""Hand review of every candidate that was read in full.

Each entry is either {"reject": reason, "note": ...} or a kept item with:
  class     continuity | ident | promo | adverts | programme | block | prelaunch | other
  also      other classes present in the same upload
  partial   True when the recording is cut/incomplete or a short excerpt of a longer break
  date      explicit air date (only when the title is wrong/ambiguous and the description states it)
  date_from_description  parse the description when the title has no date
  shows     programmes named in the title/description as airing (used for the show list)
  note      what the description says that matters (running order, times, presentation)
Items not listed here are rejected automatically (see build.py).
"""

D = lambda date, precision, kind, start, end, text, src="description": {  # noqa: E731
    "date": date, "precision": precision, "kind": kind, "start": start, "end": end, "text": text, "from": src}

# --------------------------------------------------------------------------- Internet Archive
IA = {
    "fox-kids-uk-continuity-1996-10-18-pre-launch": {
        "class": "prelaunch", "partial": False,
        "note": "Pre-launch transmission the day before launch (launch was Sat 19 Oct 1996)."},
    "fox-kids-uk-pre-launch-1996-10-18_202208": {
        "class": "prelaunch", "partial": False,
        "shows": ["Power Rangers", "Big Bad Beetleborgs", "VR Troopers"],
        "note": "Same 243 s recording as fox-kids-uk-continuity-1996-10-18-pre-launch; description names Power Rangers, Beetleborgs, VR Troopers."},
    "fox-kids-uk-continuity-1998-03-take-the-ride-promo": {
        "class": "promo", "also": ["continuity"], "partial": False,
        "note": "'Take The Ride' launch promo for the 1998 rebrand (Fox Kids Network -> Fox Kids)."},
    "fox-kids-take-the-ride-promo": {
        "class": "promo", "partial": False,
        "note": "Same 135.6 s 'Take The Ride' promo as the 23 Mar 1998 item (same uploader family)."},
    "fox-kids-uk-continuity-1998-2000": {
        "class": "continuity", "also": ["ident", "promo"], "partial": True,
        "date": D("1998-09-10/2000", "day", "range", "1998-09-10", "2000-12-31", "September 10th 1998 To 2000"),
        "note": "Compilation: description says 'September 10th 1998 to 2000' - earliest segment dated 10 Sep 1998, rest undated up to 2000."},
    "fox-kids-uk-adverts-october-2000": {
        "class": "adverts", "partial": True, "shows": ["X-Men"],
        "note": "Ad break during X-Men: The Animated Series. Tape credited to MrHammadmossop1988."},
    "sky-digital-channel-surfing-17th-november-2000": {
        "class": "other", "also": ["continuity"], "partial": True, "shows": ["X-Men"],
        "note": "Sky Digital channel surfing; includes a Fox Kids link back into X-Men."},
    "friday-17th-november-2000-nick-jr-and-fox-kids-plus-playing-games-on-opens-service": {
        "class": "block", "also": ["continuity", "adverts", "programme"], "partial": True,
        "note": "3 h 05 m home VHS of Friday 17 Nov 2000 mixing Nick Jr and Fox Kids programmes with Open interactive games. Only a fraction is Fox Kids; running order not given in description - needs viewing. Same day as the Sky Digital channel-surf item."},
    "oggy-and-the-cockroaches-on-fox-kids-uk-march-2001": {
        "class": "programme", "partial": True, "shows": ["Oggy and the Cockroaches"],
        "note": "39 s clip of Oggy as aired on Fox Kids UK."},
    "fox-kids-uk-continuity-23rd-june-2002-very-partial": {
        "class": "continuity", "also": ["ident"], "partial": True, "shows": ["Escaflowne"],
        "note": "Title gives 23 Sep 2001 (identifier says June 2002). End of a promo and a 'FoxRiders' ident back into Escaflowne."},
    "fox-kids-uk-adverts-27th-january-2004": {
        "class": "adverts", "also": ["continuity"], "partial": True, "shows": ["Big Wolf on Campus", "Spider-Man"],
        "note": "Tue 27 Jan 2004: during and after Big Wolf on Campus; next programme Spider-Man (link not captured; tape ends mid second break)."},
    "fox-kids-uk-continuity-2004": {
        "class": "continuity", "also": ["promo"], "partial": True,
        "note": "11 min of 2004 'next' links, promos and bumpers."},
    "fox-kids-2004-uk-tv-promo": {
        "class": "promo", "partial": False,
        "shows": ["Sonic X", "Robot Wars", "Shaman King", "Jackie Chan Adventures", "Teenage Mutant Ninja Turtles",
                  "Power Rangers Ninja Storm", "Totally Spies!", "Black Hole High", "The Real Ghostbusters"],
        "note": "2004 channel promo; description lists Sonic X, Robot Wars, Shaman King, Jackie Chan Adventures, TMNT, Power Rangers Ninja Storm, Totally Spies!, Black Hole High, The Real Ghostbusters."},
    "FoxKidsTheTickPromo": {
        "class": "promo", "partial": False, "shows": ["The Tick"],
        "date": D("late 1990s", "unknown", "range", "1996-10-19", "1999-12-31", "Late 90s"),
        "note": "Promo for The Tick in a 2:40pm weekday slot (timeshare era)."},
    "VitelloShinChanPart0102VHSRIPS": {
        "class": "programme", "partial": False, "shows": ["Shin Chan (Vitello dub)"],
        "note": "Home VHS recordings ('my parents recorded this') of Vitello-dub Shin Chan episodes, titled 'Jetix and Fox Kids UK'. Air dates not given. Some files carry YouTube ids, so they may be re-encodes of YouTube uploads."},
    "r.-r.-a.-w.-ninja-storm-preview-show-dustin-interview-fox-kids-2003": {
        "class": "programme", "partial": True, "shows": ["Power Rangers Ninja Storm"],
        "note": "Extract from the Ninja Storm preview show in the 'Red Ranger Alert Weekend' (presenter Jamie Rockers). IA date field says 2003-03-01; uploader calls it Jetix UK but in 2003 the channel was Fox Kids."},
    "90stvintros_united_kingdom_fox_kids": {
        "class": "other", "partial": True,
        "date": None,
        "note": "Fan compilation of 1990s Fox Kids UK programme openings (sources credited to Simon Marriott). Undated."},
    "sky-digital-kids-tv": {
        "class": "other", "partial": False,
        "note": "Sky Digital promo for its kids channels (Nickelodeon, Fox Kids, Cartoon Network, Disney Channel) - not Fox Kids continuity itself."},
    "jetix-heroes-dont-get-time-off-2004-07-uk-tv-promos": {
        "class": "promo", "partial": False, "shows": ["Power Rangers", "Teenage Mutant Ninja Turtles", "X-Men"],
        "note": "Set of 7 Jetix UK promos dated 2004-07 (range); may include ones from the Jetix-on-Fox-Kids block."},
    "super-robot-monkey-team-hyperforce-go-2004-uk-tv-promos": {
        "class": "promo", "partial": False, "shows": ["Super Robot Monkey Team Hyperforce Go!"],
        "note": "Short Jetix UK promos labelled 2004; UK premiere date unconfirmed (could be 2005)."},

    # ---- reviewed and rejected
    "uk-foxkids-heros-compilation-vhs-0442-c": {"reject": "home_video", "note": "Fox Kids Video UK sell-through VHS, not off-air."},
    "littleshopvhs": {"reject": "home_video"},
    "digimon-volume-01-2000-uk-vhs_202403": {"reject": "home_video"},
    "digimon-volume-06-2001-uk-vhs_202403": {"reject": "home_video"},
    "captain-scarlet-the-mysterons-vol.-06-2001-uk-vhs_202403": {"reject": "home_video"},
    "mighty-morphin-power-rangers-vol.-01-day-of-the-dumpster-and-high-five-1994-uk-vhs_202403": {"reject": "home_video"},
    "jetix-3_202312": {"reject": "home_video", "note": "Jetix magazine cover-disc rips (post-2005)."},
    "jetix-18": {"reject": "home_video", "note": "Jetix magazine cover-disc rips (post-2005)."},
    "jetix-magazine-disc-volume-28": {"reject": "home_video"},
    "digimon-tamers-ryos-story-fox-kids-wickid-magazine-2003": {"reject": "print", "note": "UK 'Wickid' magazine comic, Sept 2003."},
    "isbn_9781842393925": {"reject": "print", "note": "Fox Kids Annual 2004 (UK book)."},
    "sonic-x-2003-jetix-uk": {"reject": "not_off_air", "note": "Full-series episode files; nothing says they were taped off Fox Kids/Jetix UK."},
    "fox-kids-january-1998_202110": {"reject": "no_uk_evidence", "note": "87 min 'partial Fox Kids broadcast, roughly January 1998' with Power Rangers/Beetleborgs - no UK clue; probably US. Worth a look."},
    "fox-kids-take-the-ride-promo_202404": {"reject": "no_uk_evidence", "note": "30 s 'Take The Ride' promo, no country given."},
    "space-goofs-fox-kids-promo-october-1997-restored-colors": {"reject": "no_uk_evidence"},
    "fox-kids-block-2": {"reject": "no_uk_evidence", "note": "US-style 2000/01 blocks."},
    "fox-kids-blocks-2000-01": {"reject": "no_uk_evidence"},
    "fox-kids-commercials-2000": {"reject": "us_fox_kids"},
    "fox-kids-wbnx-tv-commercials-december-31-2000": {"reject": "us_fox_kids"},
    "MumfieXmasFox": {"reject": "us_fox_kids", "note": "Fox Broadcasting press material."},
    "mumfie-xmas-spot": {"reject": "us_fox_kids"},
    "mumfie-tv-spot": {"reject": "us_fox_kids"},
    "tv-mumfie-christmas-spot": {"reject": "us_fox_kids"},
    "zazoo-u-bobbys": {"reject": "us_fox_kids"},
    "fox-kids-oggy-and-the-cockroaches-promo": {"reject": "us_fox_kids"},
    "oggy-and-the-cockroaches-promo-commercial-1998-fox-kids": {"reject": "us_fox_kids"},
    "august-2002-fox-kids-promo-break-1": {"reject": "other_country", "note": "Australia."},
    "august-2002-fox-kids-promo-break-2": {"reject": "other_country", "note": "Australia."},
    "august-2002-fox-kids-promo-break-3-partial": {"reject": "other_country", "note": "Australia."},
    "september-2002-fox-kids-promo-break-partial": {"reject": "other_country", "note": "Australia."},
    "october-2002-fox-kids-promo-break-partial": {"reject": "other_country", "note": "Australia."},
    "fox-kids-ident": {"reject": "other_country", "note": "Australia."},
    "fox-kids-ident-2": {"reject": "other_country", "note": "Australia."},
    "fox-kids-ident-3": {"reject": "other_country", "note": "Australia."},
    "fox-kids-ident-4": {"reject": "other_country", "note": "Australia."},
    "fox-kids-bumper": {"reject": "other_country", "note": "Australia."},
    "fox-kids-bumper-2": {"reject": "other_country", "note": "Australia."},
    "2000-advertisement-for-fox-kids-2": {"reject": "other_country", "note": "Australian Foxtel magazine ad."},
    "2000-advertisement-for-fox-kids-2_202504": {"reject": "other_country", "note": "Australian Foxtel magazine ad."},
    "jetix-uk-continuity-and-adverts-16th-january-2005": {"reject": "outside_window", "note": "16 Jan 2005, two weeks after the full Jetix relaunch (during Power Rangers Dino Thunder). Useful reference for the end state."},
    "jetix-uk-continuity-and-adverts-31st-march-2006": {"reject": "outside_window"},
    "jetix-uk-second-final-closedown-and-launch-of-big-brave-network-uk-11th-july-2011-trial-0": {"reject": "fan_made"},
}

# UK video-game adverts by one IA uploader whose boilerplate says "As seen on ... BSkyB & Fox Kids".
# Not Fox Kids recordings, but a pool of real UK adverts of the period: listed in coverage.md as leads.
UK_AD_POOL_IA = [
    "game-boy-pocket-nintendo-1996-uk-tv-advert", "wipeout-2097-playstation-psygnosis-1996-uk-tv-advert",
    "game-boy-pocket-colours-nintendo-1997-uk-tv-advert", "lylat-wars-n-64-nintendo-1997-uk-tv-ad",
    "nuclear-strike-playstation-ea-1997-uk-tv-advert", "playstation-sony-1997-uk-tv-advert-longer",
    "fifa-road-to-world-cup-98-multiplatform-ea-1997-uk-tv-advert", "1080-snowboarding-n-64-nintendo-1998-uk-tv-advert-long",
    "ridge-racer-type-4-playstation-namco-1999-uk-tv-ad", "grand-theft-auto-2-multiplatform-rockstar-games-1999-uk-tv-ad",
    "sonic-adventure-sega-dreamcast-uk-tv-commercial-1998", "sega-bass-fishing-uk-dreamcast-tv-commercial-1999",
    "fifa-2001-multiplatform-ea-2000-uk-tv-advert", "grand-theft-auto-3-ps-2-rockstar-2002-uk-tv-ad",
    "playstation-2-chasing-rabbits-commercial-uk-2002-uhd", "fifa-football-2005-multiplatform-ea-2004-uk-tv-advert",
    "the-legend-of-zelda-the-minish-cap-gba-nintendo-2004-uk-tv-advert", "mario-kart-double-dash-game-cube-nintendo-2004-uk-tv-ad",
]
for _i in UK_AD_POOL_IA:
    IA[_i] = {"reject": "single_uk_advert_not_fox_kids_recording",
              "note": "Individual UK TV advert; Fox Kids appears only in the uploader's boilerplate 'as seen on' channel list."}

# --------------------------------------------------------------------------- YouTube
# Helpers: K(class, ...) for kept items, R(reason, note) for rejections.
def K(cls, note=None, also=(), partial=True, shows=(), **kw):
    return {"class": cls, "note": note, "also": list(also), "partial": partial, "shows": list(shows), **kw}


def R(reason, note=None):
    return {"reject": reason, "note": note}


PL = "Power Lunch (weekday block of older Power Rangers episodes; one uploader says weekday afternoons)"
YT = {
    # ---- 1996-1997
    "vseIZUoivlw": K("prelaunch", "Re-upload of the 18 Oct 1996 pre-launch tape (credits Joseph Roberts on archive.org). "
                     "Description lists every programme in the pre-launch promo.", partial=False,
                     shows=["Eek! The Cat", "The Tick", "Big Bad Beetleborgs", "The Spooktacular New Adventures of Casper",
                            "Life with Louie", "Inspector Gadget", "Samurai Pizza Cats", "Teenage Mutant Hero Turtles",
                            "Three Little Ghosts", "Rimba's Island", "Bumpety Boo", "Honeybee Hutch", "Pinocchio: The Series",
                            "Button Nose", "Jin Jin and the Panda Patrol", "X-Men", "Iron Man", "Fantastic Four",
                            "Spider-Man", "Teknoman", "Eagle Riders", "Superhuman Samurai Syber-Squad", "VR Troopers",
                            "Masked Rider", "Mighty Morphin Power Rangers", "Power Rangers Zeo", "Goosebumps"]),
    "kr4EhJgVAEM": K("prelaunch", "'Pre-Launch Promo (October 1996)', 238 s: almost certainly the same tape as the 243 s pre-launch continuity.", partial=False),
    "FBTcYPKU2eI": K("promo", "Described as the Fox Kids (UK) launch promo; no date given (launch was Oct 1996).", partial=False),
    "lWSMpb7MTIU": K("promo", "Same 35 s launch promo as FBTcYPKU2eI.", partial=False),
    "zS2KDVdCVdk": K("ident", "1997 Fox Kids Network UK ident.", partial=False),
    "NsSv2z9lfns": K("ident", "Fox Kids Network idents recorded off Astra (BSkyB) in Oct 1997.", also=["continuity"], partial=False),
    "fv45C_r7Go8": K("ident", "'Tunnel' ident credited to TVArk; uploader says Fox Kids Europe tunnel idents were also used briefly in the US "
                     "and that this one aired 1 Nov 1997 (title says 1998). Uploader also posts fictional 'AU' material - treat with care.",
                     partial=False, provenance="tvark"),
    # ---- 1998-2000
    "vVriQXFXUog": K("promo", "Compilation 1998-2000. 1998 part: 'Take The Ride' roller-coaster launch promo, Fox Kids Breakfast Club "
                     "(back-to-back Power Rangers Turbo), Beetleborgs, Ninja Turtles: The Next Mutation, Silver Surfer, spinning-logo ident. "
                     "2000 part was taken from a promo reel on an Inspector Gadget VHS (not off-air): genre promos for 'frightening' "
                     "(Goosebumps, Casper), 'heroic' (Spider-Man, X-Men), 'comedy' (Oggy) and 'action' (Power Rangers, Mystic Knights of Tir Na Nog) shows.",
                     also=["ident"], partial=True, provenance="mixed: off-air 1998 + home-video promo reel 2000",
                     shows=["Power Rangers Turbo", "Big Bad Beetleborgs", "Ninja Turtles: The Next Mutation", "Silver Surfer",
                            "Goosebumps", "Casper", "Spider-Man", "X-Men", "Oggy and the Cockroaches", "Mystic Knights of Tir Na Nog",
                            "Inspector Gadget"]),
    "pEmOdMDzay4": K("promo", "Same 365 s 1998-2000 promo compilation as vVriQXFXUog.", also=["ident"]),
    "v6lRBZTZn2E": K("promo", "'January on Fox Kids' promo plus National Geographic promo, late Dec 1998 (timeshare era).", also=["continuity"]),
    "7WVmJyRvA54": K("promo", "Fox Kids promo shown on Nickelodeon UK, mid 1999 (not Fox Kids' own air).", partial=False),
    "Vt5PxvIupPI": K("adverts", "26 min of continuity and ads around episodes of Sailor Moon (2000).", also=["continuity"], shows=["Sailor Moon"]),
    "cZnqFb73zaQ": K("continuity", "55 s of 2000 continuity."),
    # ---- 2001
    "mIxZuTw5R9k": K("adverts", "Oxo advert, Rocky and Bullwinkle, bumpers into Sailor Moon.", also=["continuity"], shows=["Rocky and Bullwinkle", "Sailor Moon"]),
    "95vMJCr46Mw": K("adverts", "During Digimon, Power Rangers and Flint the Time Detective.", also=["continuity"],
                     shows=["Digimon", "Power Rangers", "Flint the Time Detective"]),
    "PdDQ1w6DTkQ": K("adverts", "From a tape of Fox Kids, Discovery Kids and Cartoon Network recordings, early 2001.", also=["continuity"]),
    "Hec99_Sxo_I": K("adverts", "Tape recorded summer 2001; this break during Power Rangers. Tape also has Lightspeed Rescue, Lost Galaxy, "
                     "X-Men, Spider-Man, Goosebumps, Hulk, Beast Wars, Oggy, NASCAR Racers, Shinzo, Braceface.", also=["continuity"],
                     shows=["Power Rangers Lightspeed Rescue", "Power Rangers Lost Galaxy", "X-Men", "Spider-Man", "Goosebumps",
                            "The Incredible Hulk", "Beast Wars", "Oggy and the Cockroaches", "NASCAR Racers", "Shinzo", "Braceface"]),
    "mWQ3SSaQZSs": K("adverts", "During Spider-Man and X-Men.", also=["continuity"], shows=["Spider-Man", "X-Men"]),
    "P6vxBQX6xBw": K("adverts", "During Spider-Man.", also=["continuity"], shows=["Spider-Man"]),
    "HOJrQ4TahXQ": K("continuity", "Originally uploaded by bluefrogTV. Same day as the 1 Nov 2001 closedown clip."),
    "WheYH-N_4uY": K("continuity", "Continuity and closedown, Thu 1 Nov 2001 (after the Disney purchase; channel still not 24 h).", also=["ident"]),
    "SZwA1uOkPZQ": K("adverts", "Nov 2001 continuity and adverts.", also=["continuity"]),
    # ---- 2002
    "e-YKycrlJd0": K("adverts", "Wed 6 Feb 2002, 15 min.", also=["continuity"]),
    "gRF5JrZmmIQ": K("adverts", "Feb 2002, 7.5 min.", also=["continuity"]),
    "ZAbk4qnAIsQ": K("adverts", "Feb-Mar 2002, 15 min.", also=["continuity"]),
    "9FMfHNjPN6s": K("adverts", "Thu 7 Mar 2002, during and after Shinzo and Woody Woodpecker.", also=["continuity"], shows=["Shinzo", "The New Woody Woodpecker Show"]),
    "Qx8EAKZIfi8": K("adverts", "Tue 12 Mar 2002, during episodes of Shinzo.", also=["continuity"], shows=["Shinzo"]),
    "f4LCXKzv7-c": K("adverts", "22 min from one tape around Digimon, May 2002: promos for Totally Spies, Braceface, Sailor Moon, Spider-Man, Shin Chan; "
                     "Attack of the Clones 'Making Of' weekend; Fox Kids Cup football.", also=["promo", "ident", "continuity"],
                     shows=["Digimon", "Totally Spies!", "Braceface", "Sailor Moon", "Spider-Man", "Shin Chan"]),
    "-pcSYSoTLjo": K("promo", "Shin Chan promo, sponsored by Penguin Wing Dings.", partial=False, shows=["Shin Chan"]),
    "46utxt7UOSk": K("adverts", "Sat 18 May 2002, 23 min (sound slightly off).", also=["continuity"]),
    "Lu2_eXpIbeA": K("adverts", "Mon 9 Sep 2002 (date from a Sky Guide glitch + Dell ad), 27 min during " + PL + ", plus two full episodes of "
                     "'The Adventures of Brush Lee and Jackie Chain' interstitials.", also=["continuity", "promo"], shows=["Power Rangers"]),
    "WrE5ygDf6bs": K("adverts", "Fri 13 Sep 2002, 15 min during " + PL + ".", also=["continuity", "promo"], shows=["Power Rangers"]),
    "4OaV2BL8Hv4": K("adverts", "31 min from at least two Power Lunch blocks, Sep 2002.", also=["continuity", "promo"], shows=["Power Rangers"]),
    "1nekKQd-cUY": K("adverts", "33 min unbroken recording during Power Lunch, late Sep or early Oct 2002; Hamtaro, Shin Chan, Medabots, Jackie Chan "
                     "Adventures promos, Wild Force hype; ends going into an episode of Cybergirl.", also=["continuity", "promo", "ident"],
                     shows=["Power Rangers", "Hamtaro", "Shin Chan", "Medabots", "Jackie Chan Adventures", "Power Rangers Wild Force", "Cybergirl"]),
    "o1n7uYpozYc": K("adverts", "Thu 10 Oct 2002, Power Lunch: 16 min, mostly around Power Rangers.", also=["continuity", "promo", "ident"],
                     shows=["Power Rangers", "Jackie Chan Adventures", "Medabots", "Shin Chan"]),
    "GQb4jAhVvf0": K("adverts", "28 min unbroken recording around Power Rangers; a Jimmy Neutron DVD ad saying 'next Monday 14th' puts it in 7-13 Oct 2002.",
                     also=["continuity", "promo", "ident"], shows=["Power Rangers"],
                     date=D("2002-10-07/13", "day", "range", "2002-10-07", "2002-10-13", "next Monday is the 14th")),
    "v3mwyDR7Cgk": K("adverts", "Week before October half term 2002, then clips of 'Cheeky Week' itself; mostly around Power Rangers; Jackie Chan "
                     "Adventures, Totally Spies, Spider-Man, Shin Chan promos; Pox toy campaign.", also=["continuity", "promo", "ident"],
                     shows=["Power Rangers", "Jackie Chan Adventures", "Totally Spies!", "Spider-Man", "Shin Chan"]),
    "OMOIQtra0mo": K("adverts", "49 min recorded on several dates around Oct 2002: mostly Power Lunch, some 'Cheeky Half Term' continuity, "
                     "Wild Force promos.", also=["continuity", "promo"], shows=["Power Rangers", "Power Rangers Wild Force"]),
    "qWx0cD-zwe4": K("adverts", "16 min from one tape, mostly during Power Lunch around Power Rangers and Digimon, late 2002; promos for Totally Spies, "
                     "Hamtaro, Medabots, Shin Chan, Jackie Chan Adventures.", also=["continuity", "promo", "ident"],
                     shows=["Power Rangers", "Digimon", "Totally Spies!", "Hamtaro", "Medabots", "Shin Chan", "Jackie Chan Adventures"]),
    "9fP0VZ9KSVE": K("promo", "'Start Your Day' promo, Nov 2002.", partial=False),
    "V4EyPfSWppc": K("continuity", "2002 continuity (part 2)."),
    "0aFAbNQYNl0": K("continuity", "2002 continuity."),
    # ---- 2003
    "OpUoqqXzFqM": K("adverts", "Fri 24 Jan 2003, during an episode of Hamtaro.", also=["continuity"], shows=["Hamtaro"]),
    "0m_SDfNj7Nk": K("promo", "Power Rangers Ninja Storm 'coming soon' promo, Feb 2003.", partial=False, shows=["Power Rangers Ninja Storm"]),
    "xPHlmzJf7cs": K("adverts", "30 min, probably the weekend of Sat 24 - Sun 25 May 2003 (uploader's best guess), around Power Rangers: "
                     "Top 10 Power Rangers vote, Ninja Storm publicity, 'Marvellous May Half Term' Marvel week, Totally Spies, Jackie Chan Adventures.",
                     also=["continuity", "promo", "ident"], shows=["Power Rangers", "Totally Spies!", "Jackie Chan Adventures"],
                     pinned_days=["2003-05-24", "2003-05-25"]),
    "0MlLq80l-Js": K("adverts", "15 min, summer 2003 (uploader believes): around Totally Spies, Jackie Chan Adventures, Cybergirl, Digimon, Shin Chan; "
                     "promos for Ship to Shore, Black Hole High, Power Rangers.", also=["continuity", "promo", "ident"],
                     shows=["Totally Spies!", "Jackie Chan Adventures", "Cybergirl", "Digimon", "Shin Chan", "Ship to Shore", "Black Hole High", "Power Rangers"]),
    "mJvUOcLbYTw": K("adverts", "Mostly a GMTV (ITV) ad break; only two partial ads (Cookie Crisp, THINK! road safety) are from Fox Kids.", partial=True),
    # ---- 2004
    "NaMb7Qo95Jc": K("continuity", "March 2004, during Teenage Mutant Ninja Turtles.", shows=["Teenage Mutant Ninja Turtles"]),
    "EUWsTQH5XFg": K("adverts", "35 min recorded over several days around April 2004; a Sky Guide pop-up pins one of them to Sat 3 Apr 2004 "
                     "(the day the Jetix block started).", also=["continuity"], pinned_days=["2004-04-03"],
                     date=D("2004-04", "month", "month", "2004-04-01", "2004-04-30", "April 2004", "title")),
    "WEi2D-f4Nlg": K("ident", "Temporary 2004 idents, filmed at BaySixty6 skatepark and the Peace Pagoda, Battersea Park; later reused for Jetix Max.", partial=False),
    "ypOEMia_tkk": K("ident", "2004 ident.", partial=False),
    "G5vebNCRv4Y": K("adverts", "Tue 30 Nov 2004, 18 min; tape from MrHammadmossop1988.", also=["continuity"]),
    "i-H3NLbadsg": K("block", "4 h 13 min 'Fox Kids UK TV Recording (2004)', no description - the longest single Fox Kids UK recording found. "
                     "Needs viewing for date, programmes and whether breaks are intact.", also=["programme", "continuity", "adverts"], partial=None),
    "0RJALzP-PEo": K("promo", "2004 'Brand New Season' promo from a Daily Express Fox Kids DVD (not off-air).", partial=False, provenance="newspaper cover DVD"),
    "wASHjP0beKo": K("promo", "'Fox Kids becoming Jetix' promo ripped from a Sunday Times 'Best of the Month' CD, Dec 2004 (not off-air).",
                     partial=False, provenance="newspaper cover CD", date=D("2004-12", "month", "month", "2004-12-01", "2004-12-31", "December 2004 CD")),
    # ---- wide/undated
    "0Fz_P3GpZ04": K("ident", "'Drink' ident, 2002-2004 package.", partial=False),
    "W3EvYjqbi3A": K("ident", "Ident, 2002-2004 package.", partial=False),
    "Mqc02YoRNOQ": K("continuity", "27 s partial continuity, 'the 2000s'; ripped by Acidonia 150 for MrHammadmossop1988.",
                     date=D("2000s", "unknown", "range", "2000-01-01", "2004-12-31", "2000's", "title")),
    "JrREGh1duWA": K("adverts", "Fox Kids ad break, 'early 2000s'.", date=D("early 2000s", "unknown", "range", "2000-01-01", "2003-12-31", "early 2000's", "title")),
    "xaUnw9cCqeo": K("other", "22 min personal compilation of Fox Kids and Jetix UK material, 1998-2006 (tags: fox kids uk 1998-2003, jetix uk 2003-2006).",
                     also=["continuity", "ident", "promo", "adverts"], provenance="compilation"),
    "W2pI5N1m9zk": K("ident", "Animated idents from Fox Kids Europe DigiBeta master tapes (via Doki Denki's creative director); same tapes held FoxRiders, "
                     "Transfoxers and commercial idents. Pan-European package (FoxRiders idents are confirmed on UK air, e.g. 23 Sep 2001).",
                     partial=False, provenance="master tape"),
    "5AHp7cdqkMI": K("promo", "Fox Kids (UK) channel promo, 38 s, undated."),
    "old8q-JHXb0": K("promo", "Power Rangers Wild Force UK promo (Wild Force reached UK screens 2002-03).", shows=["Power Rangers Wild Force"]),
    # ---- rejected after reading
    "kX3epqJ4s9M": R("fan_made", "Uploader's own 'Fox Kids Lives!!! AU' fiction (MLP: Friendship is Magic in 1999)."),
    "aNvWMONQBXQ": R("not_broadcast", "Unused logo found in PC game files."),
    "qU13WXEi9tQ": R("pan_european_unverified", "Multi-country logo reel with an unverifiable 'design & direction' credit."),
    "dn472zwF2ZM": R("no_uk_evidence"), "zELhFWuYMW0": R("no_uk_evidence"), "BoyecP2TIgU": R("no_uk_evidence"),
    "oWGPU-Wih1g": R("other_country", "Romanian channel."),
    "_WmWUmMrDLo": R("pan_european_unverified"),
    "x2iCW_T9u2k": R("not_fox_kids_channel", "MTV UK ident."),
    "PZZrW28g32Y": R("fan_made", "'TheCartoonMan12 Style' edit."),
}

YT.update({
    # ---- batch 2 (1996-1999 presentation, timeshare handovers)
    "m9wwhsAPW4Q": K("ident", "Halloween versions of the FoxRiders idents, 2001.", partial=False,
                     date=D("2001-10", "month", "month", "2001-10-01", "2001-10-31", "Halloween 2001", "title")),
    "6M3LouB-y_s": K("ident", "2004-2005 Fox Kids/Jetix idents and promos recorded during Sonic X (source: mrpokegan2).", also=["promo"], shows=["Sonic X"]),
    "W6nJ1911wrg": K("ident", "2001 ident (audio misplaced in the upload).", partial=False),
    "senurvzvv3s": K("promo", "'Fox Kids Jetix Block' DVD promo, 2004.", partial=False),
    "KC-T_JHBqQw": K("promo", "Promo for an Oggy/Woody Woodpecker block, 2000.", partial=False, shows=["Oggy and the Cockroaches", "Woody Woodpecker"]),
    "g9C9Uhpjd48": K("promo", "'The Comedy Club' strand promo, 1996 (via TVArk).", partial=False, provenance="tvark"),
    "xiKba5_7oWI": K("promo", "Copy of the 2004 season promo.", partial=False),
    "3-Nfq2GuSnM": K("promo", "Medabots weekend promo, 2002 (from a VideotapeFTW capture).", partial=False, shows=["Medabots"]),
    "uhATIViCJ_Y": K("promo", "Monster Rancher promo, undated (originally on the Roryvhs channel).", partial=False, shows=["Monster Rancher"]),
    "IC2oXzaykfg": K("promo", "Beetleborgs Metallix promo, undated.", partial=False, shows=["Beetleborgs Metallix"]),
    "Dd2od80YW4E": K("promo", "Flint the Time Detective promo, 2001 (source: Lucas's Archive).", partial=False, shows=["Flint the Time Detective"]),
    "d6PACiGlX6E": K("continuity", "Fox Kids closedown into National Geographic Channel start-up, 1997.", also=["ident"]),
    "TDQxr4VhpNA": K("promo", "'AB (FV)' promo, 1997 (abbreviation unexplained; page unavailable)."),
    "Ib9cLLt9LBw": K("promo", "'AB (FV) 1st promo', dated 1/3/97 - read UK-style as 1 Mar 1997 (could be 3 Jan in US order)."),
    "5Oa9NsPXanU": K("promo", "'Take The Ride' 1998 launch sequence (via TVArk); uploader says it aired 1 Jan 1998.", also=["ident"], partial=False, provenance="tvark"),
    "HdgllnDp1eY": K("continuity", "'What's on' then closedown at 7pm for National Geographic Channel, 1998.", also=["promo"]),
    "q8nTQISN1nc": K("continuity", "Fox Kids Network handing over to Sky 2 (Sky Two sign-on), Aug 1997.", also=["other"]),
    "9Zpfdr5lUHI": K("continuity", "Handover at 7.00pm from Fox Kids' 'Big Ride' to National Geographic Channel, Oct 1998 (Sky analogue).", also=["ident"]),
    "yNFdc4q3qWw": K("other", "Sky 2 highlights immediately after Fox Kids Network closed for the evening, Aug 1997.", also=["continuity"],
                     date_from_description=True),
    "ViROUkQyXTE": K("promo", "Late Dec 1997 or early Jan 1998: Goosebumps, Casper, Ace Ventura; New York trip / PlayStation competition.", partial=False,
                     shows=["Goosebumps", "Casper", "Ace Ventura: Pet Detective"],
                     date=D("1997-12/1998-01", "month", "range", "1997-12-01", "1998-01-31", "late December 1997 or early January 1998")),
    "cvk1cB6qmRk": K("continuity", "Part 1 of a 10-part series cut from one long Fox Kids tape, Dec 1999 (uploader asks for help dating it; same channel "
                     "also posted a Fox Kids UK Monster Rancher promo).", also=["promo", "ident"]),
    "4VGVq5r3G0Q": K("continuity", "Dec 1999 tape, part 2.", also=["promo", "ident"]),
    "EfBpDFwr58M": K("continuity", "Dec 1999 tape, part 4.", also=["promo", "ident"]),
    "naoaE9Q0COM": K("continuity", "Dec 1999 tape, part 5.", also=["promo", "ident"]),
    "wNVUaBfwCUc": K("continuity", "Dec 1999 tape, part 6.", also=["promo", "ident"]),
    "Y8fPPVMoujQ": K("continuity", "Dec 1999 tape, part 7.", also=["promo", "ident"]),
    "fofc0pIRrEw": K("continuity", "Dec 1999 tape, second upload titled part 7 (71 s; same length as part 8 - possibly a mislabelled copy).", also=["promo", "ident"]),
    "3OkQLxXIljg": K("continuity", "Dec 1999 tape, part 8.", also=["promo", "ident"]),
    "7EJFTiumHRg": K("continuity", "Dec 1999 tape, part 9.", also=["promo", "ident"]),
    "nUcg3Kr-jRc": K("continuity", "Dec 1999 tape, part 10.", also=["promo", "ident"]),
    "wt4G_p3OxGc": K("programme", "June 1999 clip from home VHS, including the 'Xpress' show.", shows=["Xpress"]),
    "z5zw-ErsrZg": K("continuity", "'City' break leader #2 (long version) from the Fox Kids Europe master tapes.", also=["ident"], partial=False, provenance="master tape"),
    # ---- rejected after reading
    "9Sd9XxTjjAg": R("other_country", "Fox Kids Netherlands channel."),
    "Tc3FgzYBZv8": R("pan_european_unverified"), "8rANiaCaAcY": R("pan_european_unverified"),
    "_kPw70KIexY": R("fan_made", "Content-aware-scale meme edit."),
    "M2KGGf3JUX8": R("no_uk_evidence"), "o2vUZk1kcF0": R("no_uk_evidence", "'Fox Kids Rox Kids' - US slogan."),
    "jC9CQWECr18": R("home_video"),
    "FRn3sMrOSPU": R("not_broadcast", "Music track only."),
    "kVYYG1JzoHg": R("us_fox_kids", "Huntsville, Alabama uploader."),
    "6YhM_0vA-TY": R("unverified", "'Fox Kids Junior shapes, UK and Italy', no description; could not confirm it aired."),
    "pVql4Y0IULY": R("us_fox_kids", "US fan compilation."),
    "S9Rp42SS0Z0": R("us_fox_kids"), "aqVKtC060uU": R("us_fox_kids"),
    "NJxaq1XYlcA": R("no_uk_evidence"),
    "LEGR9AhjKs4": R("no_uk_evidence", "Steven Walsh channel; no country given (another of its uploads credits US collector KrudVid)."),
    "0Gzd7DuUON0": R("no_uk_evidence", "Steven Walsh channel."), "4aGNXCZ5_Mc": R("no_uk_evidence", "Steven Walsh channel."),
    "aDQb-y49wqo": R("no_uk_evidence", "Steven Walsh channel; credits KrudVid (US)."),
    "dc1Hx53UlVk": R("no_uk_evidence", "90 min 'Fox Kids 1998 VHS Part 4', no description."),
    "sUC-H8kEwSM": R("no_uk_evidence", "Bootleg tape; uploader doubts the 1998 date."),
    "IO_-gxo7QGQ": R("us_fox_kids", "Saturday 'special time' Spider-Man finale bumper."),
    "lnSc_oDmYtk": R("no_uk_evidence", "'Fox Kids Rocks Kids' - US slogan."),
    "OXBp31X2cwI": R("us_fox_kids"), "DbsMDT5L-kI": R("other_country", "Dutch uploader (Fox Kids Netherlands)."),
    "aMserc5rLZA": R("pan_european_unverified", "'Take the Ride 98 graphics package' (page unavailable)."),
})

YT.update({
    "p3nsvLGogHo": K("promo", "Power Rangers Zeo 'Powerthon' promo labelled Fox Kids UK, May 1996 - five months before the channel launched "
                     "(presumably a Fox Kids-branded strand elsewhere, e.g. Sky One).", partial=False, shows=["Power Rangers Zeo"]),
    "KdveZpudwes": K("ident", "FoxRiders package (1999/2000 Fox Kids Europe identity by Doki Denki, then Héliozo): all 10 leader themes "
                     "(City, Middle East, Halloween, Medieval, Christmas, Winter, Space, Western, Africa, Summer) + intermission/promo "
                     "sequence, from a Doki Denki DVD at 50 fps. Package = 58 leaders + 10 commercial idents.",
                     also=["continuity"], partial=False, provenance="master tape (Doki Denki DVD)",
                     date=D("1999/2000", "year", "range", "1999-01-01", "2000-12-31", "In 1999/2000, Fox Kids Europe issued a new channel identity")),
    "vvkBoiqFTlU": K("continuity", "Autumn 1999 handover. Both channels now ran all day on Sky Digital, but the analogue feeds kept the "
                     "old split, so Fox Kids is cut off mid-commercial at the switch.", also=["adverts"]),
    "5KP9sp-qpZ4": K("adverts", "Early 2001 break, full running order in description: Skips, Digimon ad, Digimon 'bloopers' promo, Bionicle, "
                     "Golden Nuggets, Chelsea Building Society, Fox Kids promo, Cheestrings, Rocky and Bullwinkle, Coco Pops/Frosted Shreddies, "
                     "Oxy Duo Pads, Laughing Cow Cheez Dippers, Children's Tax Credit.", also=["promo"], partial=False,
                     shows=["Digimon", "Rocky and Bullwinkle"]),
    "RmJf3br1RvE": R("no_uk_evidence", "Steven Walsh channel; credits KrudVid (US)."),
    "Nz3tpojfaME": R("no_uk_evidence", "Steven Walsh channel; credits KrudVid (US)."),
})

YT.update({
    "4SDxubL_tnY": K("continuity", "2001: end bumper of The Incredible Hulk, 'next' to Escaflowne (found on Lucas's Archive).", also=["ident"],
                     shows=["The Incredible Hulk", "Escaflowne"]),
    "3gMkxjQ8o9s": K("other", "Fox Kids UK seen on Sky Digital, circa 2001 (page unavailable).",
                     date=D("c.2001", "year", "year", "2001-01-01", "2001-12-31", "circa 2001", "title")),
    "S0jUpk_qJxQ": K("promo", "'This week' promo, 2002.", partial=False),
    "Bl58RO0MiB4": K("promo", "The All New Woody Woodpecker Show promo on Fox Kids UK, 2002.", partial=False, shows=["The New Woody Woodpecker Show"]),
    "P3UnZkcAqbA": R("us_fox_kids"), "U3SOxzeCozs": R("us_fox_kids", "US weekday Halloween line-up promo, aired 27 Oct 2001."),
    "lZ2r4vnHnTc": R("no_uk_evidence"), "rq1HBxIUJrg": R("no_uk_evidence"), "fW8agAtNAfw": R("no_uk_evidence"),
    "3A5UXSEP7Sw": R("no_uk_evidence", "Same uploader posts UK items, but this intro is not labelled UK."),
})

JETIX_BLOCK = D("Jetix-on-Fox-Kids period", "unknown", "range", "2004-04-03", "2004-12-31", "'Jetix on Fox Kids' (block ran 3 Apr - 31 Dec 2004)", "inferred from block name")
SKY2_ERA = D("Sky 2 timeshare period", "unknown", "range", "1996-10-19", "1997-08-31", "Sky 2 (shared slot until Aug 1997)", "inferred from Sky 2")
TITLE_ONLY = "Title/length only: page not read (YouTube bot-check stopped detail reads)."

def KT(cls, note, **kw):  # kept on title evidence only
    return K(cls, (note + " " if note else "") + TITLE_ONLY, **kw)

YT.update({
    # ---- read, batch 5
    "mb6o3moBBgk": K("adverts", "Aug 2002 continuity and adverts (Lucas's Archive).", also=["continuity"]),
    "dy7xu4I9byg": K("continuity", "'Inspector Gadget in 15 minutes' bumper, early 2002.", partial=False, shows=["Inspector Gadget"]),
    "qZEt2KRqUT0": K("continuity", "Off-air caption used while the channel was closed, 2002-2004: blue background with salient (vs the 2001 closedown's "
                     "black screen with logo). Shows the channel still closed overnight after 2002.", also=["ident"], partial=False),
    "3ydB-zGGabE": K("other", "Aug 2003 clip (contents not described).", also=["continuity"]),
    "5zwNRuWN0wk": K("other", "Mixed tape c. Aug 2003 (Sinbad film, Gamezville): mostly Cartoon Network / Sky One / Boomerang; Fox Kids promo and idents "
                     "around Spider-Man and X-Men.", also=["promo", "ident"], shows=["Spider-Man", "X-Men"]),
    "T_moK_NJ-Uk": K("ident", "2003 logos/idents (page unavailable).", partial=False),
    "no5gIxBSB_s": K("programme", "Fox Kids Europe special 'Power Rangers: The History (MMPR - Wild Force)', 2003 - one of the specials for the "
                     "UK 'Red Ranger Alert Weekend' (page unavailable).", partial=False, shows=["Power Rangers"], uk_confidence="probable"),
    "B7ihG5lyNRs": K("continuity", "Power Rangers Time Force 'don't try this at home' warning slate, May 2003.", partial=False, shows=["Power Rangers Time Force"]),
    "B-Y_OwQ-xUk": K("promo", "Promo for the Totally Spies micro-site on the Fox Kids UK website, 2003.", partial=False, shows=["Totally Spies!"]),
    "w-X7O2D2Sy4": K("continuity", "Red Ranger Alert Weekend bumpers, 2003 (page unavailable).", also=["ident"], shows=["Power Rangers"], uk_confidence="probable"),
    "0uYDYA6_Z_o": K("other", "Clips from both Fox Kids UK and Fox Kids +1, May 2003 (rt316 playlist).", also=["continuity"]),
    "tnO6PBGmeSw": K("promo", "Fox Kids UK website promo, 2004.", partial=False),
    "Ux_a14BfPds": K("other", "2004 clip (rt316 playlist).", also=["continuity"]),
    "YU4D34aCiT0": K("adverts", "22 min, Jetix-on-Fox-Kids era, during Teenage Mutant Ninja Turtles; uploader thinks all from November 2004 (long-play VHS).",
                     also=["continuity"], shows=["Teenage Mutant Ninja Turtles"],
                     date=D("2004-11", "month", "month", "2004-11-01", "2004-11-30", "all from November 2004 I think")),
    "i6yvqaw6Tgk": K("adverts", "43 min of Jetix-block continuity and adverts during Teenage Mutant Ninja Turtles, 2004.", also=["continuity"],
                     shows=["Teenage Mutant Ninja Turtles"], date=JETIX_BLOCK),
    "pYtsWJ6jq8A": K("promo", "Ninja Storm UK promo 1, 2004 (page unavailable).", partial=False, shows=["Power Rangers Ninja Storm"]),
    "v6jpJPr9RkI": K("promo", "Promos from RTL5, Fox Kids UK and TCM (1993, 1997 and 2004 - which year is Fox Kids is not stated).", partial=True, date=None),
    "29vWE4ZGAYI": K("promo", "'Jetix AB (FV)' promo, 2004 (page unavailable).", partial=False),
    "us3gQYc6Tic": K("promo", "'Welcome to Fox Kids' 2004 channel promo from the Super Mario Bros Super Show Vol. 1 UK DVD (not off-air).",
                     partial=False, provenance="home-video DVD promo"),
    "hPT_gFEhfbg": K("continuity", "Fox Kids Network closing for the night (Eek! The Cat heard scrambled) into Sky 2.", also=["other"],
                     shows=["Eek! The Cat"], date=SKY2_ERA),
    # ---- read, rejected
    "Ijv2zLyWIlk": R("pan_european_unverified"), "PM16Eb7ouWY": R("fan_made"), "Tu1nK7vzfpM": R("other_country", "Jetix Romania channel."),
    "q99K4ANFU84": R("fan_made", "6-hour US 'Hectic Halloween' recreation."), "jce7gczjdWw": R("other_country", "Poland."),
    "i06KGdfLFxE": R("fan_made"), "jzUsZ8AVxJg": R("us_fox_kids", "US homage compilation 1993-97."),
    "gg9D4lGtrlg": R("us_fox_kids"), "nXWqZNEbFVc": R("us_fox_kids", "KMSB affiliate, Dec 1996."), "dgESD2jrVb0": R("no_uk_evidence"),
    "jV-NIaHJ_Qo": R("no_uk_evidence", "Steven Walsh channel."), "GnhCiSCbEQQ": R("no_uk_evidence", "Steven Walsh channel."),
    "yTFfKpWMic8": R("home_video"),
    # ---- not read (bot-check): kept on title evidence
    "hPWMscGKacM": KT("other", "Brief Nickelodeon, Fox Kids and Sky One clips, 2002."),
    "uwp-3hh1-IM": KT("other", "Sky channel clips incl. Sky 2 and Fox Kids, 1996.",
                      date=D("1996 (Oct-Dec)", "unknown", "range", "1996-10-19", "1996-12-31", "1996", "title + launch date")),
    "Pu-zmXONqRg": KT("adverts", "Ads and continuity May 2003, 30 min; same title style as David315842's UK uploads - possibly the same tape as xPHlmzJf7cs.",
                      also=["continuity"], uk_confidence="probable"),
    "0uamkmg2r0s": KT("adverts", "Ads, continuity and promos Sep 2002; same title style as David315842's UK uploads.", also=["continuity", "promo"], uk_confidence="probable"),
    "gaQgfTlSklc": K("continuity", "6.7 min 'between The Tick and X-Men', late 1990s. Country not stated; British wording ('continuity').",
                     also=["promo", "ident"], shows=["The Tick", "X-Men"], uk_confidence="probable",
                     date=D("late 1990s", "unknown", "range", "1996-10-19", "1999-12-31", "Late 1990s", "title")),
    "xEpXRj5tTJc": KT("continuity", "Second 'late 1990s' continuity clip from the same channel as gaQgfTlSklc.", also=["promo", "ident"], uk_confidence="probable",
                      date=D("late 1990s", "unknown", "range", "1996-10-19", "1999-12-31", "late 1990s", "title")),
    "G-Dh3j11n0U": KT("continuity", "Opening of Fox Kids (UK) on launch day, Sat 19 Oct 1996.", also=["ident"]),
    "0cZeszBGR0A": KT("continuity", "Closedown into National Geographic Channel start-up, Wed 23 Dec 1998.", also=["ident"]),
    "a4Tmj7qyC0c": KT("continuity", "Jetix-on-Fox-Kids 'we'll be right back' / 'back to the show' bumpers for TMNT, 2004.", partial=False,
                      shows=["Teenage Mutant Ninja Turtles"], date=JETIX_BLOCK),
    "8n6GdGqcF68": KT("continuity", "Jetix-on-Fox-Kids WBRB/BTTS bumpers for TMNT and Sonic X, 2004.", partial=False,
                      shows=["Teenage Mutant Ninja Turtles", "Sonic X"], date=JETIX_BLOCK),
    "oUmBYkD9hZ4": KT("continuity", "Jetix-on-Fox-Kids WBRB/BTTS bumpers for Sonic X, 2004.", partial=False, shows=["Sonic X"], date=JETIX_BLOCK),
    "Vdw5fgFF3Tc": KT("continuity", "Jetix-on-Fox-Kids 'in 15 minutes' bumpers for Robot Wars and Digimon, 2004.", partial=False,
                      shows=["Robot Wars", "Digimon"], date=JETIX_BLOCK),
    "3vrLe3cmPsA": KT("other", "6 s 'Fox Kids UK Schedule' for 2/5/2000 (read UK-style: Tue 2 May 2000) - a schedule card or EPG grab; worth checking.", partial=False),
    "wH3yc-z6Pyo": KT("adverts", "'fox kids adverts vhs', undated (British wording).", uk_confidence="probable"),
    "Eef0JBTgF-s": KT("adverts", "Jetix-on-Fox-Kids continuity, promos and adverts, Dec 2004 (21 min) - the channel's last month as Fox Kids.", also=["continuity", "promo"]),
    "-73qa2uU7fg": KT("programme", "'Fox Kids Panto', 25 min - a pantomime special (a British format); date unknown.", uk_confidence="probable"),
    "pEEd9jg00uc": KT("continuity", "Halloween break leader (long version) from the Fox Kids Europe master tapes.", also=["ident"], partial=False, provenance="master tape"),
    "lBadGmHQCZc": KT("promo", "Shin Chan 'Summer Holidays' promo, 2004.", partial=False, shows=["Shin Chan"]),
    "yuRLdIIeP2A": KT("continuity", "'Cheeky Week' Woody Woodpecker 'in 15 minutes' and 'next' bumpers (Cheeky Week ran at October half term 2002).",
                      partial=False, shows=["The New Woody Woodpecker Show"]),
    "khmLgYIP5e0": KT("promo", "Power Rangers Wild Force teaser.", partial=False, shows=["Power Rangers Wild Force"]),
    "UvQml4qbRQI": KT("promo", "The New Woody Woodpecker Show on Fox Kids UK, Oct 2004.", shows=["The New Woody Woodpecker Show"]),
    "4I-oK2OYAOg": KT("programme", "The Weird Al Show on Fox Kids (UK and Ireland), Sun 16 May 1999.", shows=["The Weird Al Show"]),
    "qb0vKH36jFo": KT("continuity", "Power Rangers Time Force 'don't try this at home' warning, circa 2001/2002.", partial=False, shows=["Power Rangers Time Force"]),
    "RfS3In98tvo": KT("programme", "Red Ranger Alert Weekend history-show intro, 2003.", shows=["Power Rangers"], uk_confidence="probable"),
    "-JvpfY2TU2c": KT("promo", "Red Ranger Alert Weekend promo, 2003.", partial=False, shows=["Power Rangers"], uk_confidence="probable"),
    "-NId66Q0eHo": KT("programme", "Red Ranger Alert Weekend: Ninja Storm preview intro, 2003.", shows=["Power Rangers Ninja Storm"], uk_confidence="probable"),
    "Jpcw_DO-mG4": KT("programme", "Fox Kids Europe special 'Power Rangers Top 10 Stunts', 2003 (the May 2003 UK tape advertises the Top 10 vote).",
                      partial=False, shows=["Power Rangers"], uk_confidence="probable"),
    "xfmV-1RSCH8": KT("programme", "Fox Kids Europe special 'Power Rangers Top 10 Rangers', 2003 (the May 2003 UK tape advertises the vote).",
                      partial=False, shows=["Power Rangers"], uk_confidence="probable"),
    "lPpN-JsjUY4": KT("promo", "Power Rangers Time Force 'coming soon' promo.", partial=False, shows=["Power Rangers Time Force"]),
    "j1eM7qP_i7w": KT("continuity", "2002 continuity with the robot ident, around Power Rangers.", also=["ident"], shows=["Power Rangers"]),
    "uA8imYQwXnE": KT("promo", "Digimon season 3 (Tamers) UK promo.", partial=False, shows=["Digimon Tamers"]),
    "fUqKelV_hiw": KT("promo", "Digimon Tamers 'Friends' spoof promo.", partial=False, shows=["Digimon Tamers"]),
    "xBf2bT_s6Y4": KT("programme", "Sailor Moon opening as shown on Fox Kids UK.", partial=True, shows=["Sailor Moon"]),
    "f9PoPG83WlA": KT("promo", "Power Rangers Dino Thunder UK promos (labelled Jetix 2004).", also=[], partial=False, shows=["Power Rangers Dino Thunder"]),
    "CPGNNHA_Rpc": KT("promo", "Dino Thunder UK promo 1 (Jetix 2004).", partial=False, shows=["Power Rangers Dino Thunder"]),
    "toyBB6otr48": KT("promo", "Dino Thunder UK promo 2 (Jetix 2004).", partial=False, shows=["Power Rangers Dino Thunder"]),
    "Klnee1AEGY8": KT("promo", "Dino Thunder UK promo 3 (Jetix 2004).", partial=False, shows=["Power Rangers Dino Thunder"]),
    "DV7dOHUihVY": KT("block", "'Jetix on Fox kids 2004', 34 min.", also=["continuity", "adverts"], uk_confidence="probable", date=JETIX_BLOCK),
    "sQ5f4cL2iPA": KT("promo", "One of the 'Heroes Don't Get Time Off' Jetix UK promos.", partial=False),
    "ksLcxgnGkV8": KT("promo", "One of the 'Heroes Don't Get Time Off' Jetix UK promos.", partial=False),
    "tuTGhK-0kEo": KT("continuity", "Jetix-on-Fox-Kids continuity, Oct 2004."),
    "GkWSzX9asNw": KT("promo", "Martin Mystery promo, Jetix on Fox Kids (UK), Aug 2004.", partial=False, shows=["Martin Mystery"]),
    "RuLZqYd-_5Q": KT("continuity", "'Half Term Stars' bumper, Oct 2000 (title calls the channel 'Jetix UK (formerly FK UK)').", partial=False),
    "j4iP2y80dAU": KT("continuity", "'Jetix UK bumpers on Fox Kids UK 2003' - the Jetix block began Apr 2004, so the year may be wrong.", partial=False),
    "kCoLIt_1XtU": KT("adverts", "Single UK advert (Doh Nutters) as aired on Fox Kids/Jetix, 2004.", partial=False),
    "QAvIcWP_WKA": KT("continuity", "'Jetix on Fox Kids Continuity' (one of 7 same-titled uploads, ~2-5 min each).", uk_confidence="probable", date=JETIX_BLOCK),
    "PdGUzFpV8iw": KT("continuity", "'Jetix on Fox Kids Continuity' (one of 7).", uk_confidence="probable", date=JETIX_BLOCK),
    "jnZfJ_18iJA": KT("continuity", "'Jetix on Fox Kids Continuity' (one of 7).", uk_confidence="probable", date=JETIX_BLOCK),
    "QEE6jZrL68o": KT("continuity", "'Jetix on Fox Kids Continuity' (one of 7).", uk_confidence="probable", date=JETIX_BLOCK),
    "FW3SC_Z868c": KT("continuity", "'Jetix on Fox Kids Continuity' (one of 7).", uk_confidence="probable", date=JETIX_BLOCK),
    "3qdsmxxgHtA": KT("continuity", "'Jetix on Fox Kids Continuity' (one of 7).", uk_confidence="probable", date=JETIX_BLOCK),
    "h_qmO9KQm_k": KT("continuity", "'Jetix on Fox Kids Continuity' (one of 7).", uk_confidence="probable", date=JETIX_BLOCK),
    "77HH_xNKyus": KT("adverts", "Early Feb 2002, 897 s - same length as the Wed 6 Feb 2002 upload; treated as a copy.", also=["continuity"]),
    # ---- not read: rejected on title
    "xmgtJWOczyE": R("pan_european_unverified", "Transfoxer ident, source not given."),
    "Q1LT04mKJ7w": R("no_uk_evidence"), "b4IGA0Flbd8": R("us_fox_kids", "Mumfie US promo."), "gvehFXmcIIE": R("no_uk_evidence"),
    "dG3eaJeTUTI": R("derivative_loop", "9-hour loop of a closedown caption, not a recording."),
    "AxgonMlA_OU": R("compilation_other_countries", "Closure compilation across many feeds, 2002-2011."),
    "auf7_8uwLyU": R("no_uk_evidence", "'Fox Kids Final Closedown (2004)' - country not stated; worth checking (UK ended 31 Dec 2004)."),
    "nDkUng3dlBU": R("no_uk_evidence"), "I1q18_K8C9Q": R("no_uk_evidence"),
    "2r6FOas45yM": R("no_uk_evidence"), "e4-TLf-i4uc": R("no_uk_evidence"), "hKWT5jq3jTQ": R("us_fox_kids"),
    "APnsKeqbAp0": R("other_feed", "Fox Kids Europe/Middle East/North Africa English feed, Apr 2002 - not the UK channel."),
    "dwkpZfeTsSE": R("pan_european_unverified"), "wHzzC6CeCog": R("no_uk_evidence"), "tztUbwhU4nA": R("us_fox_kids"),
    "SOb1dJUa3TQ": R("fan_made"), "BuaMPLb16S4": R("no_uk_evidence"), "3QNrsb02nhU": R("no_uk_evidence"), "2WBLm16x450": R("no_uk_evidence"),
    "w-w5YvXLQKM": R("no_uk_evidence"), "wN7Fc2qPHiE": R("us_fox_kids"), "39PAEgN85zw": R("no_uk_evidence"), "iM3P1ukSo_w": R("home_video"),
    "ij0erpWczck": R("no_uk_evidence"), "78_y8xUNL7k": R("no_uk_evidence"), "bUiLEGtc6Ns": R("us_fox_kids"), "SfXUZeZveO4": R("no_uk_evidence"),
    "yg821fcP7Gk": R("us_fox_kids"), "iQbdwXT6rc8": R("no_uk_evidence"), "1s5avfZzJT4": R("outside_window", "Jungle Fury (2008)."),
    "yE896V0LMZk": R("no_uk_evidence"), "t0ayYvDjHGU": R("no_uk_evidence"), "OUF4PI8kqpE": R("no_uk_evidence"), "IoSqLkHb0Ps": R("no_uk_evidence"),
    "VlOt-gq5G00": R("no_uk_evidence"), "UVN2AQwO2YM": R("home_video"), "Bl7jNPUwf4Y": R("no_uk_evidence"), "2n55nscii34": R("no_uk_evidence"),
    "WcyJNefRXsY": R("no_uk_evidence"), "l6qMpD-JJi0": R("no_uk_evidence"), "JsrpXhuesUQ": R("no_uk_evidence"), "KI9gbSjOaY0": R("no_uk_evidence"),
    "_qSOOkyhYYc": R("no_uk_evidence"), "0GBvndcFNvw": R("us_fox_kids"), "sB2zN32ziLw": R("no_uk_evidence"), "pFvEsuj_vQ8": R("no_uk_evidence"),
    "EwmbpBwZPTo": R("no_uk_evidence"), "1DZ2lq0jzcY": R("no_uk_evidence"), "ZsV1hyi9R0c": R("no_uk_evidence"),
    "6rsdTTppstQ": R("us_fox_kids", "Oggy's 1998 US launch promos."), "nDI88_YfQ1w": R("us_fox_kids"), "3UtuCWDdQTo": R("us_fox_kids"),
    "4U7Kvg0lU20": R("us_fox_kids"), "7Ab6KuFcquE": R("us_fox_kids"), "lGSsnbzlKeg": R("no_uk_evidence"),
    "sgTY_aEtfgE": R("fan_made", "Remaster."), "dsgzZZSD2sw": R("no_uk_evidence"), "jshXVc-U7j4": R("unverified"),
    "UCoq9FfMrSQ": R("no_uk_evidence"), "oa7bPT3NAU8": R("no_uk_evidence"), "37WT1xW8Sek": R("no_uk_evidence"), "enbbT7m1PYY": R("no_uk_evidence"),
    "qeqD_y9zZJg": R("outside_window"), "9-SgOny-160": R("outside_window"), "wJLCbwy6tLI": R("outside_window"), "bx06Eoy4Z2E": R("outside_window"),
    "wNCnWAYDf0o": R("outside_window"), "NQq_r_AF27w": R("outside_window"), "tHwPDs1ewgg": R("outside_window"),
    "RcR4NinsfO0": R("unverified"), "vNHbnBbAHeM": R("unverified"), "sUUXVDK1t20": R("unverified"),
    "Mbvt89CQCkQ": R("other_country", "Latin America."), "R0-QIKUyec8": R("other_country", "Brazil/Portugal."),
    "RzOYeI-S0c0": R("pan_european_unverified"), "8kPcXR1uI9g": R("no_uk_evidence"), "ebKFymeJGnM": R("us_fox_kids"),
    "002wEWhMQuc": R("us_fox_kids"), "3QazYdrezYk": R("home_video"),
    "EMZmLcU999s": R("no_uk_evidence", "148 s - probably another copy of the 2004 UK channel promo."),
    "P5eG7caP-Q8": R("no_uk_evidence"), "dcT-cahNEXo": R("us_fox_kids"), "cjxuLjwZIjg": R("us_fox_kids"), "XfG3uvoWnTM": R("no_uk_evidence"),
    "H5zkDE2rwso": R("no_uk_evidence"), "W5FE0xV8l6U": R("no_uk_evidence"), "4qIkfT81hOA": R("us_fox_kids"),
    "oOJQKCS3oKQ": R("no_uk_evidence", "Probably the same 'Welcome to Fox Kids' DVD promo as us3gQYc6Tic."),
})
DUPLICATES_EXTRA = {"77HH_xNKyus": "e-YKycrlJd0",
                    "sQ5f4cL2iPA": "jetix-heroes-dont-get-time-off-2004-07-uk-tv-promos",
                    "ksLcxgnGkV8": "jetix-heroes-dont-get-time-off-2004-07-uk-tv-promos"}

# Same recording uploaded more than once: id -> id of the copy treated as primary.
DUPLICATES = {
    "fox-kids-uk-pre-launch-1996-10-18_202208": "fox-kids-uk-continuity-1996-10-18-pre-launch",
    "vseIZUoivlw": "fox-kids-uk-continuity-1996-10-18-pre-launch",
    "kr4EhJgVAEM": "fox-kids-uk-continuity-1996-10-18-pre-launch",
    "fox-kids-take-the-ride-promo": "fox-kids-uk-continuity-1998-03-take-the-ride-promo",
    "fox-kids-uk-continuity-1998-2000": "vVriQXFXUog",
    "pEmOdMDzay4": "vVriQXFXUog",
    "lWSMpb7MTIU": "FBTcYPKU2eI",
    "0RJALzP-PEo": "fox-kids-2004-uk-tv-promo",
    "xiKba5_7oWI": "fox-kids-2004-uk-tv-promo",
}
DUPLICATES.update(DUPLICATES_EXTRA)

# Recordings that are mostly another channel (only a small part is Fox Kids): listed, but their minutes are
# kept out of the month/day totals and the "richest" ranking.
MIXED = {"friday-17th-november-2000-nick-jr-and-fox-kids-plus-playing-games-on-opens-service",
         "sky-digital-channel-surfing-17th-november-2000", "sky-digital-kids-tv", "5zwNRuWN0wk", "mJvUOcLbYTw",
         "uwp-3hh1-IM", "hPWMscGKacM", "7WVmJyRvA54", "yNFdc4q3qWw"}
