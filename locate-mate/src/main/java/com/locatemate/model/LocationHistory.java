package com.locatemate.model;

import jakarta.persistence.*;
import java.time.LocalDateTime;

@Entity
@Table(name = "location_history")
public class LocationHistory {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "asset_id", nullable = false)
    private Asset asset;

    @Enumerated(EnumType.STRING)
    @Column(name = "event_type", nullable = false, length = 30)
    private HistoryEventType eventType;

    @Column(name = "from_location_path", length = 500)
    private String fromLocationPath;

    @Column(name = "to_location_path", length = 500)
    private String toLocationPath;

    @Column(name = "previous_status", length = 30)
    private String previousStatus;

    @Column(name = "new_status", length = 30)
    private String newStatus;

    @Column(name = "actor_or_borrower", length = 120)
    private String actorOrBorrower;

    @Column(length = 500)
    private String note;

    @Column(name = "logged_at", nullable = false, updatable = false)
    private LocalDateTime loggedAt;

    @PrePersist
    protected void onCreate() {
        if (this.loggedAt == null) {
            this.loggedAt = LocalDateTime.now();
        }
    }

    public Long getId() {
        return id;
    }

    public void setId(Long id) {
        this.id = id;
    }

    public Asset getAsset() {
        return asset;
    }

    public void setAsset(Asset asset) {
        this.asset = asset;
    }

    public HistoryEventType getEventType() {
        return eventType;
    }

    public void setEventType(HistoryEventType eventType) {
        this.eventType = eventType;
    }

    public String getFromLocationPath() {
        return fromLocationPath;
    }

    public void setFromLocationPath(String fromLocationPath) {
        this.fromLocationPath = fromLocationPath;
    }

    public String getToLocationPath() {
        return toLocationPath;
    }

    public void setToLocationPath(String toLocationPath) {
        this.toLocationPath = toLocationPath;
    }

    public String getPreviousStatus() {
        return previousStatus;
    }

    public void setPreviousStatus(String previousStatus) {
        this.previousStatus = previousStatus;
    }

    public String getNewStatus() {
        return newStatus;
    }

    public void setNewStatus(String newStatus) {
        this.newStatus = newStatus;
    }

    public String getActorOrBorrower() {
        return actorOrBorrower;
    }

    public void setActorOrBorrower(String actorOrBorrower) {
        this.actorOrBorrower = actorOrBorrower;
    }

    public String getNote() {
        return note;
    }

    public void setNote(String note) {
        this.note = note;
    }

    public LocalDateTime getLoggedAt() {
        return loggedAt;
    }

    public void setLoggedAt(LocalDateTime loggedAt) {
        this.loggedAt = loggedAt;
    }
}
