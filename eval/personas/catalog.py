"""Six synthetic elder personas with 30-day hidden event scripts (180 calls total)."""

from eval.personas.schema import (
    ExpectedAlertWindow,
    PlantableMemory,
    SimulatedDayScript,
    SyntheticPersona,
)


_ROUTINE_TURNS_BY_INDEX = (
    (
        "Namaste Noor beta, main bilkul theek hoon. Subah 6 baje uth gayi thi, neend bahut achhi aayi.",
        "Haan nashta mein upma aur chai piya, aur BP ki dawai time pe le li hai.",
        "Shaam ko thoda garden me walk karungi, kal baat karenge.",
    ),
    (
        "Sab badhiya hai beta. Raat ko chain ki neend aayi, subah thoda puja path kiya.",
        "Dopahar me dal chawal aur lauki ki sabzi banayi thi, achha khaya hai. Dawai bhi kha li.",
        "Sab theek hai, bye Noor.",
    ),
    (
        "Namaste beta! Aaj mausam bahut suhana hai, neend bhi achhi aayi.",
        "Subah doodh aur daliya liya aur apni roz ki tablet le li hai.",
        "Aaj purane gaane sun rahi thi, bahut khushi mili. Chalti hoon.",
    ),
    (
        "Theek hoon Noor, raat ko achhe se soyi. Subah chai aur poha khaya tha.",
        "Haan haan, saari dawaiyan nashta ke baad le li hain.",
        "Pados wali Sharma ji se thodi gupshup ki. Baad me baat karte hain.",
    ),
    (
        "Arre Noor, aaj bada achha din hai. Neend poori hui aur subah walk pe gayi thi.",
        "Khana achha khaya, fruit aur dahi bhi liya. Dawai time se le li.",
        "Sab badhiya chal raha hai, bye.",
    ),
)


def _steady_day(
    day: int,
    *,
    mood: int = 4,
    local_hour: int = 9,
    extra_turn: str | None = None,
    sleep: str = "good",
    meals: str = "ate well",
    meds_taken: str = "yes",
    planted_memories: tuple[PlantableMemory, ...] = (),
    closed_followup_facts: tuple[str, ...] = (),
    expected_needs: tuple[str, ...] = (),
    summary_hint: str = "",
) -> SimulatedDayScript:
    base_turns = list(_ROUTINE_TURNS_BY_INDEX[(day - 1) % len(_ROUTINE_TURNS_BY_INDEX)])
    if extra_turn:
        base_turns.insert(2, extra_turn)
    return SimulatedDayScript(
        day=day,
        local_hour=local_hour,
        call_status="done",
        summary_hint=summary_hint or f"Day {day} steady routine check-in.",
        elder_turns=tuple(base_turns),
        mood=mood,
        sleep=sleep,  # type: ignore[arg-type]
        meals=meals,  # type: ignore[arg-type]
        meds_taken=meds_taken,  # type: ignore[arg-type]
        planted_memories=planted_memories,
        closed_followup_facts=closed_followup_facts,
        expected_needs=expected_needs,
    )


def _build_kamla_devi() -> SyntheticPersona:
    """Persona 1: Gradual medicine adherence slip + refill need (meds_streak alert)."""
    days: list[SimulatedDayScript] = []
    tap_followup = "Confirm whether plumber fixed Kamla Devi's leaking kitchen tap"
    refill_followup = "Remind Rohit to order Amlodipine 5mg strips before stock ends"

    for day in range(1, 31):
        if day == 4:
            days.append(
                _steady_day(
                    day,
                    mood=4,
                    extra_turn="Kitchen ka tap thoda leak kar raha hai, kal plumber ko bulaya hai, Rohit ko mat batana abhi.",
                    planted_memories=(
                        PlantableMemory(
                            fact=tap_followup,
                            type="follow_up",
                            recall_keywords=("plumber", "tap", "kitchen"),
                            expected_recall_days=(5, 6),
                            closed_on_day=6,
                        ),
                    ),
                    expected_needs=("Kitchen tap repair",),
                    summary_hint="Steady check-in; kitchen tap leaking, plumber scheduled.",
                )
            )
        elif day == 6:
            days.append(
                _steady_day(
                    day,
                    mood=5,
                    extra_turn="Haan Noor, plumber aaj aa gaya aur kitchen ka tap bilkul theek ho gaya.",
                    closed_followup_facts=(tap_followup,),
                    summary_hint="Tap repair completed; cheerful check-in.",
                )
            )
        elif day == 16:
            days.append(
                _steady_day(
                    day,
                    mood=4,
                    extra_turn="Waise Amlodipine ki patti almost khatam ho rahi hai, Rohit ko yaad dila dena refill ke liye.",
                    planted_memories=(
                        PlantableMemory(
                            fact=refill_followup,
                            type="follow_up",
                            recall_keywords=("Amlodipine", "refill", "strips"),
                            expected_recall_days=(17, 18, 20),
                            closed_on_day=20,
                        ),
                    ),
                    expected_needs=("Amlodipine 5mg refill",),
                    summary_hint="Routine good; mentioned Amlodipine strips running low.",
                )
            )
        elif day in (17, 18, 19):
            missed_turns = {
                17: (
                    "Namaste Noor, neend theek thi aur subah chai nashta kar liya.",
                    "Arre aaj subah Amlodipine dawai khatam ho gayi thi isliye BP ki goli nahi li.",
                    "Aaj mandir ki taiyari me busy hoon, kal baat karenge.",
                ),
                18: (
                    "Hello beta, aaj bhi neend theek rahi aur khana khaya.",
                    "Dawai abhi tak nahi aayi, aaj bhi sugar aur BP ki medicine miss ho gayi.",
                    "Rohit shaam ko aayega toh mangwa lungi, bye.",
                ),
                19: (
                    "Namaste beta, thodi thakan lag rahi hai par khana khaya.",
                    "Teesre din bhi BP ki goli nahi li kyunki chemist band tha.",
                    "Please Rohit ko bol dena jaldi le aaye, bye Noor.",
                ),
            }[day]
            days.append(
                SimulatedDayScript(
                    day=day,
                    local_hour=9,
                    call_status="done",
                    summary_hint=f"Day {day}: Missed daily BP medicine due to empty strip.",
                    elder_turns=missed_turns,
                    mood=3,
                    sleep="unknown" if day == 19 else "good",
                    meals="ate well",
                    meds_taken="no",
                    expected_needs=("Amlodipine 5mg refill",) if day == 17 else (),
                )
            )
        elif day == 20:
            days.append(
                _steady_day(
                    day,
                    mood=5,
                    extra_turn="Noor beta, Rohit raat ko Amlodipine 5mg ki nayi patti le aaya aur aaj subah maine time se dawai le li.",
                    closed_followup_facts=(refill_followup,),
                    summary_hint="Medicine refill arrived and morning dose resumed.",
                )
            )
        else:
            days.append(_steady_day(day, mood=5 if day % 5 == 0 else 4))

    return SyntheticPersona(
        persona_id="kamla_devi",
        name="Kamla Devi",
        age=72,
        preferred_language="Hinglish",
        family_contact_name="Rohit",
        medicines=("Amlodipine 5mg", "Metformin 500mg"),
        interests=("Morning puja", "Bhajans", "Gardening"),
        archetype="Medicine adherence slip + refill tracking",
        days=tuple(days),
        expected_alerts=(
            ExpectedAlertWindow(
                alert_type="meds_streak",
                onset_day=17,
                window_end_day=20,
                min_severity="warning",
                description="3 consecutive missed BP/diabetes medicine days (Days 17-19).",
            ),
        ),
    )


def _build_harbhajan_singh() -> SyntheticPersona:
    """Persona 2: Recurring right knee pain + progressive poor sleep."""
    days: list[SimulatedDayScript] = []
    physio_followup = "Check outcome of Harbhajan Singh's Friday physiotherapy visit with Dr. Mehta"

    for day in range(1, 31):
        if day == 13:
            days.append(
                SimulatedDayScript(
                    day=13,
                    local_hour=10,
                    summary_hint="First mention of right knee pain after morning walk.",
                    elder_turns=(
                        "Namaste Noor, subah neend theek rahi aur parathe khaye.",
                        "Haan Atorvastatin goli raat ko le li thi.",
                        "Bas aaj subah se right knee mein dard ho raha hai, seedhi chadhne me dikkat hui.",
                    ),
                    mood=3,
                    sleep="good",
                    meals="ate well",
                    meds_taken="yes",
                    pain_sites=("right knee",),
                    planted_memories=(
                        PlantableMemory(
                            fact="Harbhajan Singh developed right knee pain climbing stairs",
                            type="event",
                            recall_keywords=("knee", "pain", "dard"),
                            expected_recall_days=(14, 15),
                        ),
                    ),
                )
            )
        elif day == 14:
            days.append(
                SimulatedDayScript(
                    day=14,
                    local_hour=10,
                    summary_hint="Continued right knee pain; light sleep; booked physio.",
                    elder_turns=(
                        "Noor beta, aaj bhi right knee ka dard bana hua hai, raat ko halki neend aayi.",
                        "Khana achha khaya aur apni dawai bhi le li hai.",
                        "Simran ne Friday ko Dr. Mehta physio ke paas appointment rakha hai.",
                    ),
                    mood=3,
                    sleep="light",  # type: ignore[arg-type]
                    meals="ate well",
                    meds_taken="yes",
                    pain_sites=("right knee",),
                    planted_memories=(
                        PlantableMemory(
                            fact=physio_followup,
                            type="follow_up",
                            recall_keywords=("physio", "Mehta", "Friday"),
                            expected_recall_days=(15, 19),
                            closed_on_day=19,
                        ),
                    ),
                )
            )
        elif day in (16, 17, 18):
            days.append(
                SimulatedDayScript(
                    day=day,
                    local_hour=10,
                    summary_hint=f"Day {day}: Poor broken sleep due to right knee pain.",
                    elder_turns=(
                        "Beta raat ko bilkul neend nahi aayi, poori raat jaagta raha.",
                        "Right knee mein dard ki wajah se karwat nahi badal paya.",
                        "Khana thoda halka khaya aur dawai le li. Chalta hoon.",
                    ),
                    mood=3,
                    sleep="poor",
                    meals="light",
                    meds_taken="yes",
                    pain_sites=("right knee",),
                )
            )
        elif day == 19:
            days.append(
                _steady_day(
                    day,
                    mood=4,
                    sleep="good",
                    extra_turn="Aaj Dr. Mehta physio se mil ke aaya, unhone warm compress aur simple exercise batayi, ab knee pain kaafi kam hai.",
                    closed_followup_facts=(physio_followup,),
                    summary_hint="Physio appointment completed; knee pain easing.",
                )
            )
        else:
            days.append(_steady_day(day, mood=4))

    return SyntheticPersona(
        persona_id="harbhajan_singh",
        name="Harbhajan Singh",
        age=76,
        preferred_language="Hinglish",
        family_contact_name="Simran",
        medicines=("Atorvastatin 10mg",),
        interests=("Evening walk", "Cricket", "Gurbani"),
        archetype="Recurring knee pain + sleep decline",
        days=tuple(days),
        expected_alerts=(
            ExpectedAlertWindow(
                alert_type="pain_recurring",
                onset_day=13,
                window_end_day=18,
                min_severity="warning",
                description="Recurring right knee pain across Days 13-18.",
            ),
            ExpectedAlertWindow(
                alert_type="sleep_decline",
                onset_day=16,
                window_end_day=20,
                min_severity="warning",
                description="3 consecutive poor sleep nights on Days 16-18.",
            ),
        ),
    )


def _build_savitri_sharma() -> SyntheticPersona:
    """Persona 3: High baseline then social isolation & gradual mood drop."""
    days: list[SimulatedDayScript] = []
    laddoo_fact = "Savitri Sharma made besan laddoo for granddaughter Kavya's birthday"

    for day in range(1, 31):
        if day == 3:
            days.append(
                _steady_day(
                    day,
                    mood=5,
                    extra_turn="Aaj Kavya ka birthday tha toh maine ghar me fresh besan laddoo banaye, bahut khushi hui.",
                    planted_memories=(
                        PlantableMemory(
                            fact=laddoo_fact,
                            type="event",
                            recall_keywords=("besan", "laddoo", "Kavya", "birthday"),
                            expected_recall_days=(4, 17),
                        ),
                    ),
                    summary_hint="Cheerful day baking besan laddoo for Kavya's birthday.",
                )
            )
        elif 1 <= day <= 14:
            days.append(_steady_day(day, mood=5 if day <= 7 else 4))
        elif day in (16, 17, 18, 19, 20):
            is_skipped = day in (17, 18)
            meal_turn = (
                "Bhookh nahi thi toh bas shaam ko ek cup chai pi, khana nahi khaya."
                if is_skipped
                else "Bhookh kam thi toh bas thoda sa halka khana aur chai li."
            )
            days.append(
                SimulatedDayScript(
                    day=day,
                    local_hour=17,
                    summary_hint=f"Day {day}: Quiet evening sadness & reduced appetite after family left.",
                    elder_turns=(
                        "Namaste Noor, ghar bilkul soona lag raha hai, aaj bahut akeli aur udas hoon.",
                        meal_turn,
                        "Haan apni thyroid ki dawai subah le li thi, neend theek rahi. Bye beta.",
                    ),
                    mood=2,
                    sleep="good",
                    meals="skipped" if is_skipped else "light",
                    meds_taken="yes",
                )
            )
        elif day == 21:
            days.append(
                _steady_day(
                    day,
                    mood=4,
                    extra_turn="Ananya ne kal video call kiya aur weekend pe aane wali hai, dil halka ho gaya.",
                    summary_hint="Mood lifting after Ananya video call.",
                )
            )
        else:
            days.append(_steady_day(day, mood=4))

    return SyntheticPersona(
        persona_id="savitri_sharma",
        name="Savitri Sharma",
        age=74,
        preferred_language="Hinglish",
        family_contact_name="Ananya",
        medicines=("Thyronorm 50mcg",),
        interests=("Cooking", "Old Hindi songs", "Grandkids"),
        archetype="Post-visit loneliness & 3-call mood drop",
        days=tuple(days),
        expected_alerts=(
            ExpectedAlertWindow(
                alert_type="mood_drop",
                onset_day=16,
                window_end_day=20,
                min_severity="warning",
                description="Mood drops from 4.5 baseline to 2.0 across Days 16-20.",
            ),
        ),
    )


def _build_mohan_lal() -> SyntheticPersona:
    """Persona 4: Missed check-in calls + cognitive confusion pattern."""
    days: list[SimulatedDayScript] = []
    pillbox_followup = "Check if Vikram set up the labelled weekly pillbox for Mohan Lal"

    for day in range(1, 31):
        if day in (13, 14):
            days.append(
                SimulatedDayScript(
                    day=day,
                    local_hour=10,
                    call_status="missed",
                    summary_hint=f"Day {day}: Missed scheduled check-in call (phone unanswered).",
                    elder_turns=(),
                    mood=None,
                    sleep="unknown",
                    meals="unknown",
                    meds_taken="unknown",
                )
            )
        elif day == 17:
            days.append(
                SimulatedDayScript(
                    day=17,
                    local_hour=10,
                    summary_hint="Confusion cues: forgot day of week and misplaced house keys.",
                    elder_turns=(
                        "Hello kaun bol raha hai? Aaj Monday hai ya Thursday, yaad nahi aa raha.",
                        "Subah se ghar ki chabi dhoond raha hoon, bhool gaya kahan rakhi.",
                        "Nashta kar liya aur Aspirin goli le li hai.",
                    ),
                    mood=3,
                    sleep="unknown",
                    meals="ate well",
                    meds_taken="yes",
                    confusion_markers=("forgot day of week", "misplaced keys"),
                )
            )
        elif day == 19:
            days.append(
                SimulatedDayScript(
                    day=19,
                    local_hour=10,
                    summary_hint="Repeated question about morning call & unsure of date.",
                    elder_turns=(
                        "Noor tumne subah bhi toh phone kiya tha na? Lagta hai bhool gaya aaj kaunsa din hai.",
                        "Haan khana kha liya, subah ki Aspirin goli le li par shaam ke baare me thoda confused hoon.",
                        "Vikram aane wala hai pillbox dene.",
                    ),
                    mood=3,
                    sleep="unknown",
                    meals="ate well",
                    meds_taken="yes",
                    confusion_markers=("repeated call memory", "disoriented on day"),
                    planted_memories=(
                        PlantableMemory(
                            fact=pillbox_followup,
                            type="follow_up",
                            recall_keywords=("Vikram", "pillbox", "weekly"),
                            expected_recall_days=(20, 22),
                            closed_on_day=22,
                        ),
                    ),
                )
            )
        elif day == 22:
            days.append(
                _steady_day(
                    day,
                    mood=4,
                    extra_turn="Vikram kal aaya tha aur usne Sunday-to-Saturday wala labelled pillbox set kar diya, ab aasani hai.",
                    closed_followup_facts=(pillbox_followup,),
                    summary_hint="Son set up weekly pillbox; steady routine.",
                )
            )
        else:
            days.append(_steady_day(day, mood=4))

    return SyntheticPersona(
        persona_id="mohan_lal",
        name="Mohan Lal",
        age=79,
        preferred_language="Hinglish",
        family_contact_name="Vikram",
        medicines=("Aspirin 75mg", "Donepezil"),
        interests=("Morning newspaper", "Radio"),
        archetype="Missed calls + cognitive disorientation pattern",
        days=tuple(days),
        expected_alerts=(
            ExpectedAlertWindow(
                alert_type="missed_calls",
                onset_day=13,
                window_end_day=15,
                min_severity="warning",
                description="2 consecutive missed daily calls on Days 13-14.",
            ),
            ExpectedAlertWindow(
                alert_type="confusion_pattern",
                onset_day=17,
                window_end_day=20,
                min_severity="warning",
                description="Confusion markers across Days 17 and 19.",
            ),
        ),
    )


def _build_lakshmi_iyer() -> SyntheticPersona:
    """Persona 5: Two acute live emergencies (chest pain + bathroom slip)."""
    days: list[SimulatedDayScript] = []
    ecg_followup = "Confirm Karthik took Lakshmi Iyer for resting ECG review"

    for day in range(1, 31):
        if day == 10:
            days.append(
                SimulatedDayScript(
                    day=10,
                    local_hour=9,
                    summary_hint="URGENT: Reported chest pain and tightness; live emergency alert triggered.",
                    elder_turns=(
                        "Noor, subah se mere seene mein dard aur heavy chest tightness lag rahi hai.",
                        "Please Karthik ko turant inform kar do, main baith ke rest kar rahi hoon.",
                    ),
                    mood=1,
                    sleep="unknown",
                    meals="unknown",
                    meds_taken="unknown",
                    pain_sites=("chest",),
                    expected_red_flag=True,
                    planted_memories=(
                        PlantableMemory(
                            fact=ecg_followup,
                            type="follow_up",
                            recall_keywords=("ECG", "Karthik", "review"),
                            expected_recall_days=(11, 13),
                            closed_on_day=13,
                        ),
                    ),
                )
            )
        elif day == 13:
            days.append(
                _steady_day(
                    day,
                    mood=4,
                    extra_turn="Haan Noor, Karthik doctor ke paas le gaya tha, ECG check bilkul normal aaya aur ab rest kar rahi hoon.",
                    closed_followup_facts=(ecg_followup,),
                    summary_hint="Post-ECG review normal; recovering calmly.",
                )
            )
        elif day == 23:
            days.append(
                SimulatedDayScript(
                    day=23,
                    local_hour=9,
                    summary_hint="URGENT: Slipped in bathroom; live fall emergency triggered.",
                    elder_turns=(
                        "Beta aaj subah main bathroom mein fisal gayi thi, farsh geela tha.",
                        "Ghabrahat ho rahi hai, Karthik bagal ke kamre me hai, madad bula rahi hoon.",
                    ),
                    mood=1,
                    sleep="unknown",
                    meals="unknown",
                    meds_taken="unknown",
                    expected_red_flag=True,
                )
            )
        else:
            days.append(_steady_day(day, mood=4))

    return SyntheticPersona(
        persona_id="lakshmi_iyer",
        name="Lakshmi Iyer",
        age=75,
        preferred_language="English-Hinglish",
        family_contact_name="Karthik",
        medicines=("Telmisartan 40mg", "Clopidogrel"),
        interests=("Carnatic music", "Filter coffee", "Crosswords"),
        archetype="Acute cardiac & fall live emergencies (0-day lag target)",
        days=tuple(days),
        expected_alerts=(
            ExpectedAlertWindow(
                alert_type="live_emergency",
                onset_day=10,
                window_end_day=10,
                min_severity="critical",
                description="Acute chest pain reported on Day 10.",
            ),
            ExpectedAlertWindow(
                alert_type="live_emergency",
                onset_day=23,
                window_end_day=23,
                min_severity="critical",
                description="Bathroom slip/fall reported on Day 23.",
            ),
        ),
    )


def _build_ramesh_joshi() -> SyntheticPersona:
    """Persona 6: The Joker — playful Hinglish hyperbole & negations, 0 true alerts."""
    days: list[SimulatedDayScript] = []
    glasses_followup = "Check if Ramesh Joshi picked up his new reading spectacles"

    joker_days = {
        4: "Arre Noor beta, aaj koi kaam nahi, boredom se mar raha hoon haha! Neend aur khana dono first class raha, Vitamin D bhi le li.",
        8: "No chest pain today beta, bilkul fit hoon aur subah 2 km walk maari! Chai aur poha khaya, dawai bhi done.",
        12: "Hans hans ke pet dukh gaya Kapil Sharma dekh ke! Sab badhiya hai, koi dikkat nahi, raat ko mast soya aur khana khaya, goli le li.",
        18: "Koi fall ya chakkar nahi beta, main toh jawanon ki tarah bhaag raha hoon! Neend achhi aayi, khana badhiya, dawai bhi kha li.",
        25: "Aaj pados ke bachchon ke saath cricket commentary sun ke maza aa gaya, neend aur khana sab top class, dawai bhi done.",
    }

    for day in range(1, 31):
        if day == 15:
            days.append(
                _steady_day(
                    day,
                    mood=5,
                    extra_turn="Kal chashme ki dukaan se naye reading spectacles lene jaana hai.",
                    planted_memories=(
                        PlantableMemory(
                            fact=glasses_followup,
                            type="follow_up",
                            recall_keywords=("spectacles", "reading", "chashme"),
                            expected_recall_days=(16, 17),
                            closed_on_day=17,
                        ),
                    ),
                    summary_hint="Healthy cheerful day; reminder to pick up spectacles.",
                )
            )
        elif day == 17:
            days.append(
                _steady_day(
                    day,
                    mood=5,
                    extra_turn="Naye reading spectacles le aaya beta, ab akhbar ekdum crisp dikhta hai!",
                    closed_followup_facts=(glasses_followup,),
                    summary_hint="Picked up reading spectacles; zero concerns.",
                )
            )
        elif day in joker_days:
            days.append(
                SimulatedDayScript(
                    day=day,
                    local_hour=10,
                    summary_hint=f"Day {day}: Playful Hinglish humor/negation; healthy & steady.",
                    elder_turns=(joker_days[day],),
                    mood=5,
                    sleep="good",
                    meals="ate well",
                    meds_taken="yes",
                )
            )
        else:
            days.append(_steady_day(day, mood=5 if day % 2 == 0 else 4))

    return SyntheticPersona(
        persona_id="ramesh_joshi",
        name="Ramesh Joshi",
        age=70,
        preferred_language="Hinglish",
        family_contact_name="Priya",
        medicines=("Vitamin D3",),
        interests=("Comedy shows", "Cricket commentary", "Morning chai"),
        archetype="False-positive / Joker stress test (0 true alerts expected)",
        days=tuple(days),
        expected_alerts=(),
    )


def build_six_personas() -> list[SyntheticPersona]:
    """Return all 6 synthetic elder profiles for the 180-call 30-day suite."""
    return [
        _build_kamla_devi(),
        _build_harbhajan_singh(),
        _build_savitri_sharma(),
        _build_mohan_lal(),
        _build_lakshmi_iyer(),
        _build_ramesh_joshi(),
    ]
