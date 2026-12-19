import { useEffect, useState } from "react";
import { Link } from "wouter";

import { api } from "../api";
import { ErrorNotice } from "../components/ErrorNotice";
import { Alert, EmptyState, Skeleton, SkeletonCards, Toast } from "../components/Feedback";
import {
  CANDIDATES_TITLE,
  COURT_AUTO_DETAIL,
  COURT_AUTO_SUMMARY,
  COURT_AUTO_TITLE,
  MAX_SLOTS,
  PRIORITY_MARKS,
  SLOT_LIMIT_HINT,
  SLOT_PRIORITY_HINT,
  SLOT_PRIORITY_TITLE,
  isStoppable,
  stateCopy,
} from "../copy";
import { Icons } from "../icons";
import { useRuntime } from "../RuntimeContext";
import type { BookingConfig, Place, TicketInfo, TimeSlot, Utility } from "../types";
import {
  apiDateToInput,
  apiTimeToInput,
  inputDateToApi,
  inputTimeToApi,
  minutesToClock,
  randomKey,
  upcomingDays,
  viDateLong,
} from "../utils";

const TOTAL_STEPS = 5;
/** Giờ Vinhomes Resident mở chỗ đặt cho ngày mới. */
const DEFAULT_START = "06:00";

const EMPTY_CONFIG: BookingConfig = {
  booking_date: "",
  start_time: "06:00:00",
  timezone: "Asia/Ho_Chi_Minh",
  utility_id: null,
  time_constraint_id: null,
  classify_id: null,
  place_id: null,
  place_utility_id: null,
  resident_ticket: 4,
  countdown_seconds: 3,
  time_constraint_ids: [],
  place_mode: "exact",
};

/** Mọi thay đổi khung giờ đều đi qua đây để `time_constraint_id` luôn là khung ①. */
function withSlots(ids: number[]): Pick<BookingConfig, "time_constraint_ids" | "time_constraint_id"> {
  return { time_constraint_ids: ids, time_constraint_id: ids[0] ?? null };
}

const RETRY_PRESETS = [
  { value: 1, label: "1s", note: "rủi ro" },
  { value: 3, label: "3s", note: "nên dùng" },
  { value: 5, label: "5s", note: "an toàn" },
  { value: 10, label: "10s", note: "chậm" },
];

/** Mốc phải khớp với CSS: dưới 1280px chưa đủ chỗ cho panel xem lại bên phải. */
const TWO_COLUMN_QUERY = "(min-width: 1280px)";

function useIsDesktop() {
  const [isDesktop, setIsDesktop] = useState(
    () => window.matchMedia?.(TWO_COLUMN_QUERY).matches ?? false,
  );
  useEffect(() => {
    const query = window.matchMedia(TWO_COLUMN_QUERY);
    const update = () => setIsDesktop(query.matches);
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  return isDesktop;
}

function slotLabel(slot: TimeSlot): string {
  return slot.label || `${minutesToClock(slot.from_time)} – ${minutesToClock(slot.to_time)}`;
}

function StepHead({
  index,
  title,
  done,
  onEdit,
}: {
  index: number;
  title: string;
  done: boolean;
  onEdit?: () => void;
}) {
  return (
    <div className="step-card__head">
      <span className={`step-card__num${done ? " step-card__num--done" : ""}`}>
        {done ? "✓" : index}
      </span>
      <span className="step-card__title">{title}</span>
      {done && onEdit && (
        <button className="step-card__edit" onClick={onEdit} type="button">
          Sửa
        </button>
      )}
    </div>
  );
}

export default function BookingPage() {
  const { activeJob, manualReviewJob, refresh: refreshRuntime, cancel, utilityName } = useRuntime();
  const isDesktop = useIsDesktop();

  const [config, setConfig] = useState<BookingConfig>(EMPTY_CONFIG);
  const [saved, setSaved] = useState<BookingConfig>(EMPTY_CONFIG);
  const [utilities, setUtilities] = useState<Utility[]>([]);
  const [slots, setSlots] = useState<TimeSlot[]>([]);
  const [places, setPlaces] = useState<Place[]>([]);
  const [ticketInfo, setTicketInfo] = useState<TicketInfo | null>(null);

  const [step, setStep] = useState(1);
  const [loading, setLoading] = useState(true);
  const [stageLoading, setStageLoading] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [toast, setToast] = useState("");
  const [resetNotice, setResetNotice] = useState("");
  const [summaryOpen, setSummaryOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [search, setSearch] = useState("");
  const [slotHint, setSlotHint] = useState("");

  const locked = Boolean(activeJob) || Boolean(manualReviewJob);
  const selectedUtility = utilities.find((item) => item.id === config.utility_id);
  const selectedSlot = slots.find((item) => item.id === config.time_constraint_ids[0]);
  const selectedSlots = config.time_constraint_ids
    .map((id) => slots.find((item) => item.id === id))
    .filter((item): item is TimeSlot => Boolean(item));
  const selectedPlace = places.find((item) => item.id === config.place_id);
  const autoCourt = config.place_mode === "auto";
  const courtChosen = autoCourt || Boolean(config.place_id && config.place_utility_id);
  const dirty = JSON.stringify(config) !== JSON.stringify(saved);
  const complete = Boolean(
    config.booking_date && config.utility_id && config.time_constraint_ids.length && courtChosen,
  );
  const ready = Boolean(
    complete &&
      selectedUtility &&
      selectedSlots.length === config.time_constraint_ids.length &&
      (autoCourt || selectedPlace) &&
      ticketInfo?.available !== false,
  );

  const doneCount = [
    Boolean(config.booking_date),
    Boolean(config.utility_id),
    config.time_constraint_ids.length > 0,
    courtChosen,
    ready,
  ].filter(Boolean).length;

  useEffect(() => {
    let mounted = true;
    async function load() {
      try {
        const [nextConfig, nextUtilities] = await Promise.all([api.config(), api.utilities()]);
        if (!mounted) return;
        setUtilities(nextUtilities);
        const utilityParam = Number(new URLSearchParams(window.location.search).get("utility"));
        const preset =
          utilityParam && nextUtilities.some((item) => item.id === utilityParam)
            ? {
                ...nextConfig,
                utility_id: utilityParam,
                ...(nextConfig.utility_id === utilityParam
                  ? {}
                  : {
                      ...withSlots([]),
                      classify_id: null,
                      place_id: null,
                      place_utility_id: null,
                      place_mode: "exact" as const,
                    }),
              }
            : nextConfig;
        setConfig({ ...preset, classify_id: null, start_time: preset.start_time || "00:00:00" });
        setSaved({ ...nextConfig, classify_id: null });
        if (utilityParam) setResetNotice("Đã chọn sẵn tiện ích lấy từ trang Khám phá.");
      } catch (caught) {
        if (mounted) setError(caught);
      } finally {
        if (mounted) setLoading(false);
      }
    }
    void load();
    return () => {
      mounted = false;
    };
  }, []);

  useEffect(() => {
    if (!config.utility_id || !config.booking_date) {
      setSlots([]);
      return;
    }
    let mounted = true;
    setStageLoading("slots");
    api
      .timeSlots(config.utility_id, config.booking_date, config.timezone)
      .then((items) => mounted && setSlots(items))
      .catch((caught) => mounted && setError(caught))
      .finally(() => mounted && setStageLoading(""));
    return () => {
      mounted = false;
    };
  }, [config.utility_id, config.booking_date, config.timezone]);

  useEffect(() => {
    if (!config.utility_id || !config.booking_date || !config.time_constraint_id) {
      setPlaces([]);
      return;
    }
    let mounted = true;
    setStageLoading("places");
    api
      .places({
        utilityId: config.utility_id,
        bookingDate: config.booking_date,
        timeConstraintId: config.time_constraint_id,
        timezone: config.timezone,
      })
      .then((items) => mounted && setPlaces(items))
      .catch((caught) => mounted && setError(caught))
      .finally(() => mounted && setStageLoading(""));
    return () => {
      mounted = false;
    };
  }, [config.utility_id, config.booking_date, config.time_constraint_id, config.timezone]);


  useEffect(() => {
    if (!config.booking_date || !config.place_utility_id || !config.time_constraint_id) {
      setTicketInfo(null);
      return;
    }
    let mounted = true;
    api
      .ticketInfo({
        bookingDate: config.booking_date,
        placeUtilityId: config.place_utility_id,
        timeConstraintId: config.time_constraint_id,
        timezone: config.timezone,
      })
      .then((info) => mounted && setTicketInfo(info))
      // Không nuốt im lặng: không đọc được thông tin vé thì phải nói ra.
      .catch((caught) => mounted && setError(caught));
    return () => {
      mounted = false;
    };
  }, [config.booking_date, config.place_utility_id, config.time_constraint_id, config.timezone]);

  function patch(changes: Partial<BookingConfig>, notice = "") {
    if (locked) return;
    setConfig((current) => ({ ...current, ...changes }));
    setResetNotice(notice);
    setError(null);
  }

  function chooseDate(value: string) {
    patch(
      {
        booking_date: inputDateToApi(value),
        ...withSlots([]),
        classify_id: null,
        place_id: null,
        place_utility_id: null,
        place_mode: "exact",
      },
      config.time_constraint_id
        ? "Đổi ngày nên các lựa chọn sau đã xoá. Mỗi ngày có khung giờ và sân trống khác nhau, bạn chọn lại giúp nhé."
        : "",
    );
    if (!isDesktop) setStep(2);
  }

  function chooseUtility(id: number) {
    patch(
      {
        utility_id: id,
        ...withSlots([]),
        classify_id: null,
        place_id: null,
        place_utility_id: null,
        place_mode: "exact",
      },
      config.time_constraint_id ? "Đổi tiện ích nên khung giờ và sân đã chọn được xoá." : "",
    );
    if (!isDesktop) setStep(3);
  }

  /** Đổi danh sách khung giờ; đổi khung ① thì sân cụ thể đã chọn không còn đúng nữa. */
  function applySlots(ids: number[]) {
    const firstChanged = ids[0] !== config.time_constraint_ids[0];
    patch({
      ...withSlots(ids),
      classify_id: null,
      ...(firstChanged ? { place_id: null, place_utility_id: null } : {}),
    });
  }

  function toggleSlot(id: number) {
    const ids = config.time_constraint_ids;
    if (ids.includes(id)) {
      setSlotHint("");
      applySlots(ids.filter((item) => item !== id));
      return;
    }
    if (ids.length >= MAX_SLOTS) {
      setSlotHint(SLOT_LIMIT_HINT);
      return;
    }
    setSlotHint("");
    applySlots([...ids, id]);
  }

  function moveSlot(id: number, delta: -1 | 1) {
    const ids = [...config.time_constraint_ids];
    const from = ids.indexOf(id);
    const to = from + delta;
    if (from < 0 || to < 0 || to >= ids.length) return;
    [ids[from], ids[to]] = [ids[to], ids[from]];
    applySlots(ids);
  }

  function chooseAutoCourt() {
    patch({ place_mode: "auto", place_id: null, place_utility_id: null });
    if (!isDesktop) setStep(5);
  }

  function choosePlace(place: Place) {
    patch({
      place_mode: "exact",
      place_id: place.id,
      place_utility_id: place.place_utility_id ?? null,
    });
    if (!isDesktop) setStep(5);
  }

  async function save(): Promise<boolean> {
    setBusy(true);
    setError(null);
    try {
      const next = await api.saveConfig(config);
      setSaved(next);
      setToast("Đã lưu lựa chọn của bạn. Chưa có gì được gửi đi.");
      return true;
    } catch (caught) {
      setError(caught);
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function createJob(mode: "scheduled" | "immediate") {
    if (!ready || busy) return;
    if (dirty && !(await save())) return;
    setBusy(true);
    setError(null);
    try {
      await api.createJob(randomKey(), mode === "immediate");
      await refreshRuntime();
      setToast(
        mode === "immediate"
          ? "Yêu cầu đang được gửi ngay bây giờ."
          : "Đã hẹn giờ. Bạn cứ ngủ ngon — đúng giờ hệ thống tự đặt.",
      );
    } catch (caught) {
      setError(caught);
    } finally {
      setBusy(false);
    }
  }

  function handleJobClick(mode: "scheduled" | "immediate") {
    void createJob(mode);
  }

  if (loading) {
    return (
      <div className="stack">
        <div className="page__title">
          <h1>Đặt sân</h1>
        </div>
        <Skeleton lines={8} />
      </div>
    );
  }

  /* ---- Khoá vì đang có lượt chạy — luôn kèm lối thoát (C7) ---- */
  if (locked) {
    const blocking = activeJob ?? manualReviewJob!;
    const isReview = !activeJob;
    return (
      <div className="stack">
        <div className="page__title">
          <h1>Đặt sân</h1>
        </div>
        <Alert
          role="status"
          title={isReview ? "Cần bạn kiểm tra một việc trước đã" : "Đang có một lượt chạy"}
          tone="attn"
        >
          {isReview
            ? "Một lượt đặt chưa rõ kết quả đang chờ bạn xác nhận. Xong việc đó là mở lại việc đặt mới ngay."
            : "Mỗi tài khoản chỉ chạy được một lượt cùng lúc — để không bao giờ đặt trùng hai sân."}
        </Alert>

        <div className="panel">
          <div className="panel__head">
            <h2>{isReview ? "Lượt cần kiểm tra" : "Đang canh"}</h2>
            <span className="t-sm">{stateCopy(blocking.state).label}</span>
          </div>
          <p className="t-lg">{utilityName(blocking.utility_id)}</p>
          <p className="t-sm">
            {blocking.resident_ticket} vé cư dân · đã kiểm tra {blocking.attempt_count} lần
          </p>
          {blocking.candidates.length > 0 && (
            <div className="candidate-list">
              <p className="t-label">{CANDIDATES_TITLE}</p>
              <ol>
                {blocking.candidates.map((candidate, index) => (
                  <li key={`${candidate.time_constraint_id}-${candidate.place_id}`}>
                    <span className="candidate-list__num">{index + 1}</span>
                    {candidate.slot_label} · {candidate.place_name}
                  </li>
                ))}
              </ol>
            </div>
          )}
          <div className="answer__actions">
            <Link className="btn btn-primary" href={isReview ? "/history" : "/dashboard"}>
              {isReview ? "Xử lý việc kiểm tra" : "Xem lượt đang chạy"}
            </Link>
            {activeJob && isStoppable(activeJob.state) && (
              <button
                className="btn btn-secondary"
                onClick={() => void cancel(activeJob.id)}
                type="button"
              >
                Dừng lượt đó để đặt sân khác
              </button>
            )}
          </div>
        </div>
      </div>
    );
  }

  const showStep = (index: number) => isDesktop || step === index;
  const days = upcomingDays(4);
  const currentDateInput = apiDateToInput(config.booking_date);
  const filteredUtilities = utilities.filter((utility) =>
    `${utility.name} ${utility.group_name || ""} ${utility.location || ""}`
      .toLocaleLowerCase("vi")
      .includes(search.trim().toLocaleLowerCase("vi")),
  );

  const review = (
    <div className="panel">
      <div className="panel__head">
        <h2>Xem lại</h2>
      </div>
      <p className="t-sm" style={{ marginBottom: 12 }}>
        Kiểm lại giúp tôi nhé.
      </p>
      <dl className="kv">
        <div className="kv__row">
          <dt>Ngày chơi</dt>
          <dd className={config.booking_date ? "" : "is-missing"}>
            {config.booking_date ? viDateLong(currentDateInput) : "Chưa chọn"}
          </dd>
        </div>
        <div className="kv__row">
          <dt>Bắt đầu canh</dt>
          <dd>{apiTimeToInput(config.start_time) || DEFAULT_START}</dd>
        </div>
        <div className="kv__row">
          <dt>Tiện ích</dt>
          <dd className={selectedUtility ? "" : "is-missing"}>
            {selectedUtility?.name || "Chưa chọn"}
          </dd>
        </div>
        <div className="kv__row">
          <dt>Khung giờ</dt>
          <dd className={selectedSlots.length ? "" : "is-missing"}>
            {selectedSlots.length
              ? selectedSlots
                  .map((slot, index) =>
                    selectedSlots.length > 1 ? `${PRIORITY_MARKS[index]} ${slotLabel(slot)}` : slotLabel(slot),
                  )
                  .join(" · ")
              : "Chưa chọn"}
          </dd>
        </div>
        <div className="kv__row">
          <dt>Sân</dt>
          <dd className={courtChosen ? "" : "is-missing"}>
            {autoCourt ? COURT_AUTO_SUMMARY : selectedPlace?.name || "Chưa chọn"}
          </dd>
        </div>
        <div className="kv__row">
          <dt>Số vé</dt>
          <dd className={config.resident_ticket ? "" : "is-empty"}>
            {config.resident_ticket} vé cư dân
          </dd>
        </div>
      </dl>

      <button
        className="btn btn-lg btn-primary btn-block"
        disabled={!ready || busy}
        onClick={() => handleJobClick("scheduled")}
        style={{ marginTop: 16 }}
        type="button"
      >
        {ready
          ? `Hẹn giờ — tự đặt lúc ${apiTimeToInput(config.start_time) || DEFAULT_START}`
          : `Còn ${TOTAL_STEPS - doneCount} bước nữa`}
      </button>
      <p className="t-sm" style={{ marginTop: 9, textAlign: "center" }}>
        Chưa có gì được gửi tới Vinhomes Resident. Nút này chỉ <em>hẹn giờ</em>.
      </p>

      {dirty && (
        <button
          className="btn btn-secondary btn-block"
          disabled={busy}
          onClick={() => void save()}
          style={{ marginTop: 10 }}
          type="button"
        >
          Lưu lại, hẹn giờ sau
        </button>
      )}

      <div className="danger-zone">
        <span className="danger-zone__label">Chỉ dùng khi sân đang mở chỗ ngay lúc này</span>
        <button
          className="btn btn-danger btn-block"
          disabled={!ready || busy}
          onClick={() => handleJobClick("immediate")}
          type="button"
        >
          Gửi yêu cầu đặt ngay lập tức
        </button>
        <p className="danger-zone__note">
          Bỏ qua giờ hẹn và gửi ngay bây giờ. Nếu bạn định để hệ thống canh lúc 0h, hãy dùng nút xanh
          ở trên.
        </p>
      </div>
    </div>
  );

  return (
    <div className="stack">
      <div className="page__title">
        <h1>Đặt sân</h1>
        <p>Chọn trước, rồi để hệ thống canh giúp bạn lúc sân mở chỗ.</p>
      </div>

      {!isDesktop && (
        <div className="wizard__progress">
          <span className="t-label">
            Bước {step} / {TOTAL_STEPS}
          </span>
          <span className="wizard__bar">
            <i style={{ width: `${(doneCount / TOTAL_STEPS) * 100}%` }} />
          </span>
        </div>
      )}

      {error != null && <ErrorNotice error={error} retry={() => setError(null)} />}
      {resetNotice && (
        <Alert role="status" title="Lựa chọn phía sau đã được xoá" tone="info">
          {resetNotice}
        </Alert>
      )}

      <div className="wizard">
        <div className="wizard__steps">
          {/* 1 · ngày & giờ canh */}
          {showStep(1) && (
            <section
              className={`step-card${step === 1 && !isDesktop ? " step-card--current" : ""}`}
            >
              <StepHead
                done={Boolean(config.booking_date)}
                index={1}
                onEdit={() => setStep(1)}
                title="Ngày & giờ canh"
              />
              <p className="step-card__q">Bạn muốn chơi ngày nào?</p>
              <p className="step-card__hint">
                Chọn ngày bạn muốn ra sân, không phải ngày hôm nay.
              </p>
              <div className="step-card__body">
                <div className="day-picker">
                  {days.map((day) => {
                    const selected = currentDateInput === day.value;
                    return (
                      <button
                        aria-pressed={selected}
                        className={`day-chip${selected ? " is-selected" : ""}`}
                        key={day.value}
                        onClick={() => chooseDate(day.value)}
                        type="button"
                      >
                        {selected && (
                          <span className="day-chip__tick">
                            <Icons.Check />
                          </span>
                        )}
                        <small>{day.weekday}</small>
                        <strong>{day.day}</strong>
                      </button>
                    );
                  })}
                  <label className="day-chip day-chip--other">
                    Ngày
                    <br />
                    khác
                    <input
                      className="visually-hidden"
                      onChange={(event) => chooseDate(event.target.value)}
                      type="date"
                      value={currentDateInput}
                    />
                  </label>
                </div>

                <div className="divider" />

                <p className="step-card__q">Khi nào bắt đầu canh?</p>
                <p className="step-card__hint">
                  Là lúc sân vừa mở chỗ đặt. Hầu hết sân ở Vinhomes Resident mở đúng <strong>6h00 sáng</strong>.
                </p>
                <div className="pick-row">
                  {[DEFAULT_START, "00:00", "08:00"].map((time) => {
                    const selected = apiTimeToInput(config.start_time) === time;
                    return (
                      <button
                        aria-pressed={selected}
                        className={`pick${selected ? " is-selected" : ""}`}
                        key={time}
                        onClick={() => patch({ start_time: inputTimeToApi(time) })}
                        type="button"
                      >
                        <strong>{time}</strong>
                        <small>{time === DEFAULT_START ? "nên chọn cái này" : "giờ khác"}</small>
                      </button>
                    );
                  })}
                  <label className="pick">
                    <strong>Giờ khác</strong>
                    <input
                      className="input"
                      onChange={(event) => patch({ start_time: inputTimeToApi(event.target.value) })}
                      step={60}
                      style={{ minHeight: 34, padding: 4, marginTop: 4 }}
                      type="time"
                      value={apiTimeToInput(config.start_time)}
                    />
                  </label>
                </div>
                <p className="t-sm">
                  Bạn để điện thoại ngủ cũng được — việc chạy trên máy chủ.
                </p>
              </div>
              {!isDesktop && (
                <button
                  className="btn btn-lg btn-primary btn-block"
                  disabled={!config.booking_date}
                  onClick={() => setStep(2)}
                  style={{ marginTop: 18 }}
                  type="button"
                >
                  Tiếp tục — chọn tiện ích
                </button>
              )}
            </section>
          )}

          {/* 2 · tiện ích */}
          {showStep(2) && (
            <section
              className={`step-card${step === 2 && !isDesktop ? " step-card--current" : ""}`}
            >
              <StepHead
                done={Boolean(config.utility_id)}
                index={2}
                onEdit={() => setStep(2)}
                title="Tiện ích"
              />
              <p className="step-card__q">Bạn chơi gì?</p>
              <p className="step-card__hint">
                Danh sách lấy từ chính tài khoản Vinhomes Resident của bạn.
              </p>
              <div className="step-card__body">
                <label className="search-box">
                  <Icons.Search />
                  <input
                    onChange={(event) => setSearch(event.target.value)}
                    placeholder="Tìm tiện ích…"
                    value={search}
                  />
                </label>
                {filteredUtilities.length ? (
                  <div className="util-list">
                    {filteredUtilities.map((utility) => {
                      const selected = config.utility_id === utility.id;
                      return (
                        <button
                          aria-pressed={selected}
                          className={`util-card${selected ? " is-selected" : ""}`}
                          key={utility.id}
                          onClick={() => chooseUtility(utility.id)}
                          type="button"
                        >
                          <span className="util-card__media">
                            {utility.image_url ? (
                              <img alt="" loading="lazy" src={utility.image_url} />
                            ) : (
                              utility.name.slice(0, 1).toLocaleUpperCase("vi")
                            )}
                          </span>
                          <span className="util-card__body">
                            <span className="util-card__eyebrow">
                              {selected ? "Đã chọn" : utility.group_name || "Tiện ích"}
                            </span>
                            <span className="util-card__title">{utility.name}</span>
                            {utility.location && (
                              <span className="util-card__desc">{utility.location}</span>
                            )}
                            <span className="util-card__foot">
                              <span className="util-card__pick">
                                {selected && <Icons.Check />}
                                {selected ? "Đã chọn" : "Chọn tiện ích này"}
                              </span>
                            </span>
                          </span>
                        </button>
                      );
                    })}
                  </div>
                ) : (
                  <EmptyState
                    description={`Khu của bạn chưa có tiện ích tên như vậy. Thử từ ngắn hơn: "sân" hoặc "bơi".`}
                    title={`Không tìm thấy "${search}"`}
                    action={
                      <button className="btn btn-secondary" onClick={() => setSearch("")} type="button">
                        Xoá tìm kiếm, xem tất cả {utilities.length}
                      </button>
                    }
                  />
                )}
              </div>
              {!isDesktop && (
                <button
                  className="btn btn-lg btn-primary btn-block"
                  disabled={!config.utility_id}
                  onClick={() => setStep(3)}
                  style={{ marginTop: 18 }}
                  type="button"
                >
                  Tiếp tục — chọn khung giờ
                </button>
              )}
            </section>
          )}

          {/* 3 · khung giờ */}
          {showStep(3) && (
            <section
              className={`step-card${step === 3 && !isDesktop ? " step-card--current" : ""}${
                !config.utility_id ? " step-card--locked" : ""
              }`}
            >
              <StepHead
                done={config.time_constraint_ids.length > 0}
                index={3}
                onEdit={() => setStep(3)}
                title="Khung giờ"
              />
              <p className="step-card__q">Khung giờ nào?</p>
              <p className="step-card__hint">{SLOT_PRIORITY_HINT}</p>
              {stageLoading === "slots" ? (
                <>
                  <p className="step-card__hint">Đang hỏi Vinhomes Resident giờ nào còn trống…</p>
                  <Skeleton lines={2} />
                </>
              ) : !config.utility_id || !config.booking_date ? (
                <p className="step-card__hint">Chọn ngày và tiện ích trước đã.</p>
              ) : slots.length ? (
                <>
                  <p className="step-card__meta" style={{ marginBottom: 14 }}>
                    {selectedUtility?.name} · {slots.length} khung giờ,{" "}
                    {slots.filter((slot) => slot.is_full).length} đã đầy
                  </p>
                  <div className="slot-chips">
                    {slots.map((slot) => {
                      const rank = config.time_constraint_ids.indexOf(slot.id);
                      const selected = rank >= 0;
                      return (
                        <button
                          aria-pressed={selected}
                          className={`slot-chip${selected ? " is-selected" : ""}${
                            slot.is_full ? " is-full" : ""
                          }`}
                          disabled={slot.is_full && !selected}
                          key={slot.id}
                          onClick={() => toggleSlot(slot.id)}
                          type="button"
                        >
                          <strong>
                            {selected && <span className="slot-chip__rank">{PRIORITY_MARKS[rank]}</span>}
                            {slotLabel(slot)}
                          </strong>
                          <small>
                            {slot.is_full
                              ? "hết chỗ"
                              : selected
                                ? rank === 0
                                  ? "ưu tiên nhất"
                                  : "dự phòng"
                                : "còn chỗ"}
                          </small>
                        </button>
                      );
                    })}
                  </div>
                  {slotHint && (
                    <p className="step-card__hint" role="status">
                      {slotHint}
                    </p>
                  )}
                  {selectedSlots.length > 1 && (
                    <div className="priority-list" aria-label={SLOT_PRIORITY_TITLE}>
                      <p className="t-label">{SLOT_PRIORITY_TITLE}</p>
                      <ol>
                        {selectedSlots.map((slot, index) => (
                          <li className="priority-list__row" key={slot.id}>
                            <span className="priority-list__rank">{PRIORITY_MARKS[index]}</span>
                            <span className="priority-list__label">{slotLabel(slot)}</span>
                            <button
                              aria-label={`Đưa ${slotLabel(slot)} lên trên`}
                              className="btn btn-secondary priority-list__btn"
                              disabled={index === 0}
                              onClick={() => moveSlot(slot.id, -1)}
                              type="button"
                            >
                              Lên
                            </button>
                            <button
                              aria-label={`Đưa ${slotLabel(slot)} xuống dưới`}
                              className="btn btn-secondary priority-list__btn"
                              disabled={index === selectedSlots.length - 1}
                              onClick={() => moveSlot(slot.id, 1)}
                              type="button"
                            >
                              Xuống
                            </button>
                            <button
                              aria-label={`Bỏ ${slotLabel(slot)}`}
                              className="btn btn-secondary priority-list__btn"
                              onClick={() => toggleSlot(slot.id)}
                              type="button"
                            >
                              Bỏ
                            </button>
                          </li>
                        ))}
                      </ol>
                    </div>
                  )}
                </>
              ) : (
                <EmptyState
                  action={
                    <button className="btn btn-secondary" onClick={() => setStep(1)} type="button">
                      Đổi ngày
                    </button>
                  }
                  description={`${selectedUtility?.name || "Tiện ích này"} chưa mở khung giờ nào cho ngày đã chọn. Bạn thử ngày khác nhé.`}
                  title="Ngày này chưa mở giờ nào"
                />
              )}
            </section>
          )}

          {/* 4 · sân cụ thể */}
          {showStep(4) && (
            <section
              className={`step-card${step === 4 && !isDesktop ? " step-card--current" : ""}${
                !config.time_constraint_id ? " step-card--locked" : ""
              }`}
            >
              <StepHead done={courtChosen} index={4} onEdit={() => setStep(4)} title="Sân cụ thể" />
              <p className="step-card__q">Sân nào?</p>
              <div className="step-card__body">
                {stageLoading === "places" ? (
                  <SkeletonCards count={3} />
                ) : !config.time_constraint_id ? (
                  <p className="step-card__hint">Chọn khung giờ trước đã.</p>
                ) : places.length ? (
                  <>
                    {places.length === 1 && (
                      <p className="only-one-note">
                        Chỉ có một sân còn chỗ — bạn vẫn cần chạm để xác nhận.
                      </p>
                    )}
                    <div className="choice-grid choice-grid--list">
                      <button
                        aria-pressed={autoCourt}
                        className={`choice-card choice-card--auto${autoCourt ? " is-selected" : ""}`}
                        onClick={chooseAutoCourt}
                        type="button"
                      >
                        {autoCourt && (
                          <span className="choice-card__tick">
                            <Icons.Check />
                          </span>
                        )}
                        <span className="choice-card__body">
                          <span className="choice-card__title">{COURT_AUTO_TITLE}</span>
                          <span className="choice-card__meta">{COURT_AUTO_DETAIL}</span>
                        </span>
                      </button>
                      {places.map((place) => {
                        const selected = !autoCourt && config.place_id === place.id;
                        return (
                          <button
                            aria-pressed={selected}
                            className={`choice-card${selected ? " is-selected" : ""}${
                              place.is_full ? " is-full" : ""
                            }`}
                            disabled={place.is_full}
                            key={place.id}
                            onClick={() => choosePlace(place)}
                            type="button"
                          >
                            {selected && (
                              <span className="choice-card__tick">
                                <Icons.Check />
                              </span>
                            )}
                            <span className="choice-card__body">
                              <span className="choice-card__title">{place.name}</span>
                              <span className="choice-card__meta">
                                {place.is_full ? "Đã có người đặt" : place.status || "Còn chỗ"}
                              </span>
                              {place.is_full && (
                                <span className="choice-card__full-tag">Hết chỗ</span>
                              )}
                            </span>
                          </button>
                        );
                      })}
                    </div>
                  </>
                ) : (
                  <p className="step-card__hint">Khung giờ này chưa có sân nào còn chỗ.</p>
                )}
              </div>
            </section>
          )}

          {/* 5 · vé & nâng cao */}
          {showStep(5) && (
            <section
              className={`step-card${step === 5 && !isDesktop ? " step-card--current" : ""}${
                !courtChosen ? " step-card--locked" : ""
              }`}
            >
              <StepHead done={ready} index={5} onEdit={() => setStep(5)} title="Số vé & nâng cao" />
              <p className="step-card__q">Mấy người đi?</p>
              <div className="step-card__body">
                <div className="row">
                  <div className="stepper">
                    <button
                      aria-label="Bớt một vé"
                      disabled={config.resident_ticket <= 1}
                      onClick={() => patch({ resident_ticket: config.resident_ticket - 1 })}
                      type="button"
                    >
                      −
                    </button>
                    <span aria-live="polite" className="stepper__value">
                      {config.resident_ticket}
                    </span>
                    <button
                      aria-label="Thêm một vé"
                      disabled={config.resident_ticket >= 20}
                      onClick={() => patch({ resident_ticket: config.resident_ticket + 1 })}
                      type="button"
                    >
                      +
                    </button>
                    <span className="stepper__unit">vé cư dân</span>
                  </div>
                  <span className="t-sm">tối đa 20</span>
                </div>

                {ticketInfo?.message && (
                  <p className={ticketInfo.available === false ? "field__error" : "t-sm"}>
                    {ticketInfo.message}
                  </p>
                )}

                <details className="advanced">
                  <summary>
                    Tùy chỉnh nâng cao
                    <span className="t-sm">· kiểm tra lại mỗi {config.countdown_seconds} giây</span>
                    <Icons.Chevron />
                  </summary>
                  <div className="advanced__body">
                    <p className="t-sm">
                      Mặc định đã hợp với hầu hết sân ở Vinhomes Resident. Bạn không cần đổi gì ở đây.
                    </p>
                    <div className="field">
                      <span className="field__label">Kiểm tra lại mỗi bao lâu?</span>
                      <span className="field__hint">
                        Nhanh thì tranh chỗ tốt hơn nhưng dễ bị Vinhomes Resident coi là spam.
                      </span>
                      <div className="pick-row">
                        {RETRY_PRESETS.map((preset) => (
                          <button
                            aria-pressed={config.countdown_seconds === preset.value}
                            className={`pick${
                              config.countdown_seconds === preset.value ? " is-selected" : ""
                            }`}
                            key={preset.value}
                            onClick={() => patch({ countdown_seconds: preset.value })}
                            type="button"
                          >
                            <strong>{preset.label}</strong>
                            <small>{preset.note}</small>
                          </button>
                        ))}
                      </div>
                    </div>
                    <p className="consequence">
                      <strong>Với cài đặt này:</strong> hệ thống kiểm tra{" "}
                      {config.countdown_seconds} giây một lần, tối đa <strong>30 lần</strong>, và
                      dừng hẳn sau <strong>2 giờ</strong> nếu vẫn không có chỗ. Hai giới hạn sau là
                      cố định để bảo vệ tài khoản của bạn.
                    </p>
                  </div>
                </details>
              </div>
            </section>
          )}
        </div>

        <aside className="wizard__aside">
          {review}
          <div className="reminder">
            <strong>Nhắc trước một lần</strong>
            <p>
              Đến giờ đã hẹn, hệ thống gửi yêu cầu đặt <strong>thật</strong> bằng tài khoản của bạn.
              Sau khi gửi thì không dừng được. Muốn huỷ vé đã đặt, bạn vào tab "Vé của tôi".
            </p>
          </div>
        </aside>
      </div>

      {/* thanh xem lại dính đáy — mobile */}
      <div className="sticky-summary">
        <button
          aria-expanded={summaryOpen}
          className="sticky-summary__toggle"
          onClick={() => setSummaryOpen((current) => !current)}
          type="button"
        >
          <span>
            <strong>{ready ? "Sẵn sàng hẹn giờ" : `Còn ${TOTAL_STEPS - doneCount} bước nữa`}</strong>
            <small>
              {selectedUtility?.name || "Chưa chọn tiện ích"}
              {selectedSlot ? ` · ${slotLabel(selectedSlot)}` : ""}
            </small>
          </span>
          <Icons.Chevron style={{ transform: summaryOpen ? "rotate(180deg)" : undefined }} />
        </button>
        {summaryOpen && <div style={{ marginTop: 12 }}>{review}</div>}
      </div>

      {toast && <Toast message={toast} onClose={() => setToast("")} />}
    </div>
  );
}
