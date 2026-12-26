package com.pmvnexus.app.ui

import android.annotation.SuppressLint
import android.content.Context
import android.view.MotionEvent
import android.view.ViewConfiguration
import android.widget.FrameLayout
import kotlin.math.abs

/**
 * Wraps the player: a clear vertical swipe is taken here (onStart(leftHalf), then onMove(share):
 * how far up (+) or down (-) from where it started, as a share of 80 % of the height); a quick
 * double tap reports its third (-1 left, 0 middle, 1 right). Everything else -- taps, the
 * controls, sideways seeking -- goes to the player as usual.
 */
@SuppressLint("ViewConstructor")
class GestureFrame(
    context: Context,
    var gestures: Boolean,
    private val onStart: (leftHalf: Boolean) -> Unit,
    private val onMove: (share: Float) -> Unit,
    private val onDoubleTap: (third: Int) -> Unit,
) : FrameLayout(context) {
    private val slop = ViewConfiguration.get(context).scaledTouchSlop
    private val doubleTime = ViewConfiguration.getDoubleTapTimeout().toLong()
    private var downX = 0f
    private var downY = 0f
    private var downAt = 0L
    private var lastTapAt = 0L
    private var lastTapX = 0f
    private var moved = false
    private var dragging = false

    override fun onInterceptTouchEvent(ev: MotionEvent): Boolean {
        if (!gestures) return false
        when (ev.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                downX = ev.x
                downY = ev.y
                downAt = ev.eventTime
                moved = false
                dragging = false
            }
            MotionEvent.ACTION_MOVE -> {
                val dy = ev.y - downY
                val dx = ev.x - downX
                if (abs(dx) > slop || abs(dy) > slop) moved = true
                if (!dragging && ev.pointerCount == 1 && abs(dy) > slop * 2 && abs(dy) > abs(dx) * 1.5f) {
                    dragging = true
                    onStart(downX < width / 2f)
                    return true
                }
            }
            MotionEvent.ACTION_UP -> {
                if (!moved && ev.eventTime - downAt < 300) {
                    if (ev.eventTime - lastTapAt < doubleTime && abs(ev.x - lastTapX) < width / 4f) {
                        lastTapAt = 0L
                        val third = when { ev.x < width / 3f -> -1; ev.x > width * 2 / 3f -> 1; else -> 0 }
                        onDoubleTap(third)
                    } else {
                        lastTapAt = ev.eventTime
                        lastTapX = ev.x
                    }
                }
            }
        }
        return dragging
    }

    @SuppressLint("ClickableViewAccessibility")
    override fun onTouchEvent(ev: MotionEvent): Boolean {
        if (!dragging) return false
        when (ev.actionMasked) {
            MotionEvent.ACTION_MOVE -> onMove((downY - ev.y) / (height * 0.8f).coerceAtLeast(1f))
            MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> dragging = false
        }
        return true
    }
}
