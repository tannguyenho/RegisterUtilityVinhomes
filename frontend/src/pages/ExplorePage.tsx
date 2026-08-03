import { Fragment, useDeferredValue, useEffect, useRef, useState } from "react";
import { Link } from "wouter";

import { api } from "../api";
import { ErrorNotice } from "../components/ErrorNotice";
import { EmptyState, Skeleton, SkeletonCards } from "../components/Feedback";
import { Icons } from "../icons";
import type { Category, Place, TimeSlot, Utility } from "../types";
import {
  inputDateToApi,
  minutesToClock,
  todayInput,
  upcomingDays,
  viDateLong,
} from "../utils";

const TZ = "Asia/Ho_Chi_Minh";
/** Nhịp nghỉ giữa hai khung giờ, để không bị Vinhomes Resident chặn vì gọi dày. */
const RATE_LIMIT_GAP_MS = 500;

type SlotDetail = {
  slotId: number;
  places: Place[];
};

function slotLabel(slot: TimeSlot): string {
  return slot.label || `${minutesToClock(slot.from_time)} – ${minutesToClock(slot.to_time)}`;
}

function slotStart(slot: TimeSlot): string {
  return slot.label?.split(/[–-]/)[0]?.trim() || minutesToClock(slot.from_time);
}

export default function ExplorePage() {
  const [categories, setCategories] = useState<Category[]>([]);
  const [utilities, setUtilities] = useState<Utility[]>([]);
  const [group, setGroup] = useState<number | null>(null);
  const [search, setSearch] = useState("");
  const deferredSearch = useDeferredValue(search);
  const [selected, setSelected] = useState<Utility | null>(null);
  const [date, setDate] = useState(todayInput());
  const [slots, setSlots] = useState<TimeSlot[]>([]);
  const [details, setDetails] = useState<SlotDetail[]>([]);
  const [openSlot, setOpenSlot] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [slotsLoading, setSlotsLoading] = useState(false);
  const [detailsLoading, setDetailsLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [loadedCount, setLoadedCount] = useState(0);
  /** Tăng mỗi lần bắt đầu lượt tải mới hoặc đổi lựa chọn; vòng lặp đang chạy sẽ tự thoát. */
  const loadToken = useRef(0);

  async function loadCatalog(refresh = false) {
    setError(null);
    if (refresh) setSyncing(true);
    else setLoading(true);
    try {
      const [nextUtilities, nextCategories] = await Promise.all([
        api.utilities(refresh),
        api.categories(),
      ]);
      setUtilities(nextUtilities);
      setCategories(nextCategories);
      if (selected) {
        setSelected(nextUtilities.find((item) => item.id === selected.id) || null);
      }
    } catch (caught) {
      setError(caught);
    } finally {
      setLoading(false);
      setSyncing(false);
    }
  }

  useEffect(() => {
    void loadCatalog();
  }, []);

  useEffect(() => {
    if (!selected || !date) {
      setSlots([]);
      return;
    }
    let mounted = true;
    setSlotsLoading(true);
    setDetails([]);
    setOpenSlot(null);
    setLoadedCount(0);
    loadToken.current += 1;
    api
      .timeSlots(selected.id, inputDateToApi(date), TZ)
      .then((items) => mounted && setSlots(items))
      .catch((caught) => mounted && setError(caught))
      .finally(() => mounted && setSlotsLoading(false));
    return () => {
      mounted = false;
    };
  }, [selected?.id, date]);

  /**
   * Chi tiết từng sân là hành động rõ ràng của người dùng, không tự chạy:
   * mỗi khung giờ tốn hai lượt gọi tới API thật của Vinhomes Resident.
   *
   * Chạy TUẦN TỰ, không Promise.all. Bắn 8 khung giờ cùng lúc là 16 request
   * trong một nhịp — đúng thứ làm Vinhomes Resident trả HTTP 429. Chậm hơn
   * nhưng đây là thao tác người dùng chủ động bấm, và kết quả hiện dần từng khung.
   */
  async function loadDetails() {
    if (!selected) return;
    const token = (loadToken.current += 1);
    setDetailsLoading(true);
    setError(null);
    setDetails([]);
    setLoadedCount(0);
    try {
      for (const slot of slots) {
        // Đổi ngày hoặc đổi tiện ích giữa chừng thì bỏ dở, không bắn tiếp
        // request cho lựa chọn đã cũ.
        if (token !== loadToken.current) return;
        const classifies = await api.classifies({
          utilityId: selected.id,
          bookingDate: inputDateToApi(date),
          timeConstraintId: slot.id,
          timezone: TZ,
        });
        if (token !== loadToken.current) return;
        const classify = classifies.find((item) => !item.is_full) ?? classifies[0];
        const places = classify
          ? await api.places({
              utilityId: selected.id,
              bookingDate: inputDateToApi(date),
              timeConstraintId: slot.id,
              classifyId: classify.id,
              timezone: TZ,
            })
          : [];
        if (token !== loadToken.current) return;
        // Hiện ngay từng khung giờ vừa xong, không chờ cả loạt.
        setDetails((current) => [...current, { slotId: slot.id, places }]);
        setLoadedCount((current) => current + 1);
        await new Promise((resolve) => setTimeout(resolve, RATE_LIMIT_GAP_MS));
      }
    } catch (caught) {
      if (token === loadToken.current) setError(caught);
    } finally {
      if (token === loadToken.current) setDetailsLoading(false);
    }
  }

  const filtered = utilities.filter((utility) => {
    const groupMatches = group === null || utility.group_id === group;
    const haystack = `${utility.name} ${utility.name_en || ""} ${utility.group_name || ""} ${
      utility.location || ""
    }`.toLocaleLowerCase("vi");
    return groupMatches && haystack.includes(deferredSearch.trim().toLocaleLowerCase("vi"));
  });

  /* ---------- danh sách tiện ích ---------- */
  if (!selected) {
    return (
      <div className="stack">
        <div className="page__title">
          <h1>Khám phá</h1>
          <p>Xem sân nào còn chỗ. Không đặt gì cả.</p>
        </div>

        <div className="row">
          <label className="search-box" style={{ flex: 1, minWidth: 200 }}>
            <Icons.Search />
            <input
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Tìm tiện ích, khu vực…"
              value={search}
            />
          </label>
          <button
            className="btn btn-secondary"
            disabled={syncing}
            onClick={() => void loadCatalog(true)}
            type="button"
          >
            {syncing ? <span aria-hidden="true" className="spinner" /> : <Icons.Refresh />}
            {syncing ? "Đang tải lại" : "Làm mới"}
          </button>
        </div>

        {syncing && (
          <p className="t-sm" role="status">
            Đang tải lại từ Vinhomes Resident. Danh sách cũ vẫn dùng được trong lúc chờ.
          </p>
        )}
        {error != null && <ErrorNotice error={error} retry={() => void loadCatalog()} />}

        {loading ? (
          <SkeletonCards count={6} />
        ) : (
          <>
            <div className="stat-row">
              <div className="stat">
                <strong>{utilities.length}</strong>
                <small>tiện ích</small>
              </div>
              <div className="stat">
                <strong>{categories.length}</strong>
                <small>nhóm</small>
              </div>
              <div className="stat">
                <strong>{utilities.filter((item) => item.has_time_constraint).length}</strong>
                <small>đặt được</small>
              </div>
            </div>

            <div aria-label="Lọc theo nhóm" className="filter-rail">
              <button
                className={group === null ? "is-active" : ""}
                onClick={() => setGroup(null)}
                type="button"
              >
                Tất cả · {utilities.length}
              </button>
              {categories.map((category) => (
                <button
                  className={group === category.id ? "is-active" : ""}
                  key={category.id}
                  onClick={() => setGroup(category.id)}
                  type="button"
                >
                  {category.name} · {category.utility_count}
                </button>
              ))}
            </div>

            {filtered.length ? (
              <div className="util-list">
                {filtered.map((utility) => (
                  <button
                    className="util-card"
                    key={utility.id}
                    onClick={() => setSelected(utility)}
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
                        {utility.group_name || "Tiện ích"}
                      </span>
                      <span className="util-card__title">{utility.name}</span>
                      <span className="util-card__desc">
                        {utility.location ||
                          utility.description ||
                          "Vinhomes Resident không mô tả vị trí cho tiện ích này."}
                      </span>
                      <span className="util-card__foot">
                        <span
                          className={`badge badge--${utility.has_time_constraint ? "ok" : "neutral"}`}
                        >
                          {utility.has_time_constraint ? <Icons.Check /> : <Icons.Square />}
                          {utility.has_time_constraint ? "Đặt được" : "Vào tự do"}
                        </span>
                        <span className="util-card__cta">
                          Xem chỗ trống
                          <Icons.Arrow />
                        </span>
                      </span>
                    </span>
                  </button>
                ))}
              </div>
            ) : (
              <EmptyState
                action={
                  <button className="btn btn-secondary" onClick={() => setSearch("")} type="button">
                    Xoá tìm kiếm, xem tất cả {utilities.length}
                  </button>
                }
                description={`Khu của bạn chưa có tiện ích tên như vậy. Thử từ ngắn hơn: "sân" hoặc "bơi".`}
                title={`Không tìm thấy "${search}"`}
              />
            )}
          </>
        )}
      </div>
    );
  }

  /* ---------- chi tiết một tiện ích ---------- */
  const days = upcomingDays(4);
  const detailFor = (slotId: number) => details.find((item) => item.slotId === slotId);
  const courtNames = Array.from(
    new Set(details.flatMap((detail) => detail.places.map((place) => place.name))),
  );
  const openDetail = openSlot === null ? null : detailFor(openSlot);
  const openSlotItem = slots.find((slot) => slot.id === openSlot);

  return (
    <div className="stack">
      <button className="btn btn-ghost" onClick={() => setSelected(null)} type="button">
        <Icons.ArrowLeft />
        Tất cả tiện ích
      </button>

      <div className="page__title">
        <p className="t-label">{selected.group_name || "Tiện ích"}</p>
        <h1>{selected.name}</h1>
        <p>{selected.location || selected.description || "Vinhomes Resident không mô tả vị trí."}</p>
      </div>

      {!selected.has_time_constraint ? (
        <EmptyState
          action={
            <Link className="btn btn-secondary" href="/explore">
              Xem tiện ích khác
            </Link>
          }
          description="Tiện ích này không mở khung giờ đặt trước — cư dân vào tự do. Không có gì để canh ở đây cả."
          title="Không cần đặt trước"
        />
      ) : (
        <>
          <div className="panel">
            <div className="panel__head">
              <h2>Xem ngày nào?</h2>
            </div>
            <div className="day-picker">
              {days.map((day) => {
                const active = date === day.value;
                return (
                  <button
                    aria-pressed={active}
                    className={`day-chip${active ? " is-selected" : ""}`}
                    key={day.value}
                    onClick={() => setDate(day.value)}
                    type="button"
                  >
                    {active && (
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
                  onChange={(event) => setDate(event.target.value)}
                  type="date"
                  value={date}
                />
              </label>
            </div>
          </div>

          {error != null && <ErrorNotice error={error} retry={() => void loadDetails()} />}

          <div className="panel">
            <div className="panel__head">
              <h2>Chỗ trống {viDateLong(date)}</h2>
              <span className="t-sm">cập nhật khi bạn mở trang</span>
            </div>

            {slotsLoading ? (
              <Skeleton lines={5} />
            ) : slots.length === 0 ? (
              <EmptyState
                description={`${selected.name} chưa mở khung giờ nào cho ngày này. Bạn thử ngày khác xem sao.`}
                title="Chưa có khung giờ nào"
              />
            ) : (
              <>
                <div className="legend" style={{ marginBottom: 14 }}>
                  <span>
                    <i className="cell--free" />
                    còn chỗ
                  </span>
                  <span>
                    <i className="cell--full" />
                    hết chỗ
                  </span>
                  <span>
                    <i className="cell--closed" />
                    không mở
                  </span>
                </div>

                {/* Dải chỗ trống — một hàng mỗi khung giờ, đọc được trong một cái nhìn */}
                <div className="avail-strip-wrap">
                  <div className="avail-strip">
                    {slots.map((slot) => {
                      const detail = detailFor(slot.id);
                      const free = detail?.places.filter((place) => !place.is_full).length ?? 0;
                      const total = detail?.places.length ?? 0;
                      return (
                        <button
                          aria-expanded={openSlot === slot.id}
                          className={`avail-row${openSlot === slot.id ? " is-active" : ""}`}
                          key={slot.id}
                          onClick={() => setOpenSlot(openSlot === slot.id ? null : slot.id)}
                          type="button"
                        >
                          <span className="avail-row__time">{slotStart(slot)}</span>
                          <span className="avail-row__cells">
                            {total ? (
                              detail!.places.map((place) => (
                                <i
                                  className={`cell ${place.is_full ? "cell--full" : "cell--free"}`}
                                  key={place.id}
                                />
                              ))
                            ) : (
                              <i className={`cell ${slot.is_full ? "cell--full" : "cell--free"}`} />
                            )}
                          </span>
                          <span className="avail-row__count">
                            {total ? `${free}/${total}` : slot.is_full ? "hết" : "còn"}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                  <p className="t-sm" style={{ marginTop: 10 }}>
                    Số bên phải là "còn / tổng". Chạm một hàng để xem tên từng sân.
                  </p>
                </div>

                {/* Lưới sân × giờ — chỉ mở ở màn hình rộng, và chỉ khi đã tải chi tiết */}
                {courtNames.length > 0 && (
                  <div className="matrix">
                    <div
                      className="matrix__grid"
                      style={{
                        gridTemplateColumns: `132px repeat(${details.length}, minmax(64px, 1fr))`,
                      }}
                    >
                      <span />
                      {details.map((detail) => {
                        const slot = slots.find((item) => item.id === detail.slotId);
                        return (
                          <span className="matrix__head" key={detail.slotId}>
                            {slot ? slotStart(slot) : "—"}
                          </span>
                        );
                      })}
                      {courtNames.map((court) => (
                        <Fragment key={court}>
                          <span className="matrix__rowlabel">{court}</span>
                          {details.map((detail) => {
                            const place = detail.places.find((item) => item.name === court);
                            const tone = !place
                              ? "cell--closed"
                              : place.is_full
                                ? "cell--full"
                                : "cell--free";
                            return (
                              <span
                                className={`matrix__cell ${tone}`}
                                key={`${court}-${detail.slotId}`}
                              >
                                {!place ? "" : place.is_full ? "Hết" : "Còn"}
                              </span>
                            );
                          })}
                        </Fragment>
                      ))}
                      <span className="matrix__rowlabel">Còn / tổng</span>
                      {details.map((detail) => (
                        <span className="matrix__total" key={`total-${detail.slotId}`}>
                          {detail.places.filter((place) => !place.is_full).length}/
                          {detail.places.length}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                {details.length === 0 && !detailsLoading && (
                  <button
                    className="btn btn-secondary btn-block"
                    onClick={() => void loadDetails()}
                    style={{ marginTop: 14 }}
                    type="button"
                  >
                    Xem chi tiết từng sân ·{" "}
                    {Math.ceil((slots.length * RATE_LIMIT_GAP_MS) / 1000)}s
                  </button>
                )}

                {detailsLoading && (
                  <div style={{ marginTop: 14 }}>
                    <div className="row" style={{ gap: 10 }}>
                      <span aria-hidden="true" className="spinner" style={{ color: "var(--brand)" }} />
                      <span className="t-sm" role="status">
                        Đang kiểm tra từng khung giờ… {loadedCount}/{slots.length} · còn khoảng{" "}
                        {Math.max(
                          1,
                          Math.ceil(((slots.length - loadedCount) * RATE_LIMIT_GAP_MS) / 1000),
                        )}
                        s
                      </span>
                    </div>
                    <span className="bar-row__track" style={{ display: "block", marginTop: 8 }}>
                      <span
                        className="bar-row__fill"
                        style={{ width: `${slots.length ? (loadedCount / slots.length) * 100 : 0}%` }}
                      />
                    </span>
                  </div>
                )}
              </>
            )}
          </div>

          {openDetail && openSlotItem && (
            <div className="panel">
              <div className="panel__head">
                <h2>{slotLabel(openSlotItem)}</h2>
                <span className="t-sm">
                  {openDetail.places.length} sân ·{" "}
                  {openDetail.places.filter((place) => !place.is_full).length} còn chỗ
                </span>
              </div>
              {openDetail.places.map((place) => (
                <div
                  className={`place-row${place.is_full ? " is-full" : ""}`}
                  key={place.id}
                >
                  <strong>{place.name}</strong>
                  <span className={`badge badge--${place.is_full ? "neutral" : "ok"}`}>
                    {place.is_full ? <Icons.Cross /> : <Icons.Check />}
                    {place.is_full ? "Hết chỗ" : "Còn chỗ"}
                  </span>
                </div>
              ))}
            </div>
          )}

          <div className="panel">
            <Link className="btn btn-lg btn-primary btn-block" href={`/booking?utility=${selected.id}`}>
              Hẹn giờ đặt {selected.name}
            </Link>
            <p className="t-sm" style={{ marginTop: 10, textAlign: "center" }}>
              Trang này chỉ <strong>đọc</strong> — không có nút nào ở đây gửi yêu cầu đặt. Bấm nút
              xanh là sang màn Đặt sân với lựa chọn đã điền sẵn.
            </p>
          </div>
        </>
      )}
    </div>
  );
}
