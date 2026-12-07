.pragma library

function hoverMayOpen(card) {
    return !!card.hoverOpens && !!card.engaged && !card.opened && !card.suppressed
}

function leaveCloses(card) {
    return !!card.hoverOpens && !card.engaged && !card.pinned && !card.holding
}

function outsideCloses(card) {
    return !!card.opened && !card.holding && (!!card.pinned || !card.hoverOpens)
}

function sticky(card) {
    return !!card && !!card.opened && (!!card.pinned || !card.hoverOpens || !!card.holding)
}
function mayClaim(current, card, explicit) {
    return !current || current === card || !!explicit || !sticky(current)
}

function barPressCloses(card, source) {
    return !!card && !!card.opened && !card.hoverOpens && !card.holding && source !== card.triggerItem
}

function passive(card) {
    if (!card || !card.opened) return false
    if (card.pinned) return !card.focusOnPin
    return !card.hoverOpens
}

function idleCloses(card, now) {
    if (!card.opened || !(card.idleClose > 0) || card.holding) return false
    return now - card.lastActivity >= card.idleClose
}
