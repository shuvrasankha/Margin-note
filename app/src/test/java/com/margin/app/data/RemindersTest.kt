package com.margin.app.data

import org.junit.Assert.assertEquals
import org.junit.Test
import java.time.ZoneId
import java.time.ZonedDateTime

class RemindersTest {
    private val zone = ZoneId.of("Asia/Kolkata")
    private fun at(day: Int, h: Int, m: Int) = ZonedDateTime.of(2026, 11, day, h, m, 0, 0, zone) // Nov 10, 2026 is a Tuesday

    @Test fun morningOffersAllFour() {
        val c = reminderChoices(at(10, 10, 7)).toMap()
        assertEquals(listOf("In 1 hour", "This evening", "Tomorrow morning", "Next week"), reminderChoices(at(10, 10, 7)).map { it.first })
        assertEquals(at(10, 11, 10), c["In 1 hour"]) // rounded up to 5 minutes
        assertEquals(at(10, 18, 0), c["This evening"])
        assertEquals(at(11, 9, 0), c["Tomorrow morning"])
        assertEquals(at(16, 9, 0), c["Next week"]) // the next Monday
    }

    @Test fun noEveningAfterFive() {
        val c = reminderChoices(at(10, 17, 30))
        assertEquals(listOf("In 1 hour", "Tomorrow morning", "Next week"), c.map { it.first })
        assertEquals(at(10, 18, 30), c[0].second) // already on a 5-minute mark
    }

    @Test fun nextWeekOnSundayIsntTomorrow() {
        val c = reminderChoices(at(29, 10, 0)).toMap() // a Sunday
        assertEquals(at(30, 9, 0), c["Tomorrow morning"])
        assertEquals(at(7, 9, 0).plusMonths(1), c["Next week"]) // Monday, Dec 7
    }

    // Repeat works in the phone's zone; these use the JVM default, so build times in it.
    private fun local(day: Int, h: Int) = ZonedDateTime.of(2026, 11, day, h, 0, 0, 0, ZoneId.systemDefault()).toInstant().toEpochMilli()

    @Test fun weekdaysSkipTheWeekend() {
        assertEquals(local(17, 9), Repeat.WEEKDAYS.after(local(16, 9))) // Mon → Tue
        assertEquals(local(23, 9), Repeat.WEEKDAYS.after(local(20, 9))) // Fri → Mon
        assertEquals(local(23, 9), Repeat.WEEKDAYS.firstAt(local(21, 9))) // set on a Saturday: starts Monday
        assertEquals(local(21, 9), Repeat.DAILY.firstAt(local(21, 9)))
    }

    @Test fun snoozeLengths() {
        val now = at(29, 22, 15)
        assertEquals(at(29, 22, 25), snoozeUntil(10, now))
        assertEquals(at(30, 9, 0), snoozeUntil(SNOOZE_TOMORROW, now))
    }
}
