package com.pmvnexus.app.ui

import android.annotation.SuppressLint
import android.content.Context
import android.view.MotionEvent
import android.view.ViewConfiguration
import android.widget.FrameLayout
import kotlin.math.abs

/**
 * Wraps the player: a clear vertical swipe is taken here (left half: brightness, right half: volume);
 * everything else -- taps, the controls, sideways seeking -- goes to the player as usual.
 * onStart(leftHalf) when a swipe starts; onMove(share) as it goes: how far up (+) or down (-) from
 * where it started, as a share of 80 % of the height.
 */
@SuppressLint("ViewConstructor")
class GestureFrame(
    context: Context,
    private val gestures: Boolean,
    private val onStart: (leftHalf: Boolean) -> Unit,
    private val onMove: (share: Float) -> Unit,
) : FrameLayout(context) {
    private val slop = ViewConfiguration.get(context).scaledTouchSlop
    private var downX = 0f
    private var downY = 0f
    private var dragging = false

    override fun onInterceptTouchEvent(ev: MotionEvent): Boolean {
        if (!gestures) return false
        when (ev.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                downX = ev.x
                downY = ev.y
                dragging = false
            }
            MotionEvent.ACTION_MOVE -> {
                val dy = ev.y - downY
                val dx = ev.x - downX
                if (!dragging && ev.pointerCount == 1 && abs(dy) > slop * 2 && abs(dy) > abs(dx) * 1.5f) {
                    dragging = true
                    onStart(downX < width / 2f)
                    return true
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
