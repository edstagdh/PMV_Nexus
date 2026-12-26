package com.pmvnexus.app

import org.json.JSONArray
import org.json.JSONObject

/*
 * 4.4.0: small, null-safe readers for the server's JSON. The app works on the server's own answers
 * (JSONObject) rather than a class per page, so a new field on the server never breaks it.
 */

/** The text of a key ("" for a missing key, null or an empty value); numbers become text. */
fun JSONObject?.str(key: String, fallback: String = ""): String {
    if (this == null || !has(key) || isNull(key)) return fallback
    val v = opt(key) ?: return fallback
    val s = when (v) {
        is Double -> if (v % 1.0 == 0.0 && kotlin.math.abs(v) < 1e15) v.toLong().toString() else v.toString()
        else -> v.toString()
    }
    return s.ifEmpty { fallback }
}

fun JSONObject?.int(key: String, fallback: Int = 0): Int =
    if (this == null || !has(key) || isNull(key)) fallback else (opt(key) as? Number)?.toInt() ?: optString(key).toDoubleOrNull()?.toInt() ?: fallback

fun JSONObject?.long(key: String, fallback: Long = 0L): Long =
    if (this == null || !has(key) || isNull(key)) fallback else (opt(key) as? Number)?.toLong() ?: optString(key).toDoubleOrNull()?.toLong() ?: fallback

fun JSONObject?.dbl(key: String, fallback: Double = 0.0): Double =
    if (this == null || !has(key) || isNull(key)) fallback else (opt(key) as? Number)?.toDouble() ?: optString(key).toDoubleOrNull() ?: fallback

/** A number, or null when the key is missing or null. */
fun JSONObject?.num(key: String): Double? =
    if (this == null || !has(key) || isNull(key)) null else (opt(key) as? Number)?.toDouble() ?: optString(key).toDoubleOrNull()

fun JSONObject?.bool(key: String, fallback: Boolean = false): Boolean =
    if (this == null || !has(key) || isNull(key)) fallback else when (val v = opt(key)) {
        is Boolean -> v
        is Number -> v.toInt() != 0
        is String -> v.equals("true", true) || v == "1"
        else -> fallback
    }

/** The key is there with a value (not JSON null). */
fun JSONObject?.present(key: String): Boolean = this != null && this.has(key) && !this.isNull(key)

fun JSONObject?.obj(key: String): JSONObject? = if (this == null) null else optJSONObject(key)

fun JSONObject?.arr(key: String): JSONArray = (if (this == null) null else optJSONArray(key)) ?: JSONArray()

/** A list of texts (objects in it give their "name"). */
fun JSONObject?.strs(key: String): List<String> = arr(key).strs()

fun JSONObject?.objs(key: String): List<JSONObject> = arr(key).objs()

fun JSONArray?.strs(): List<String> {
    if (this == null) return emptyList()
    val out = ArrayList<String>(length())
    for (i in 0 until length()) {
        when (val v = opt(i)) {
            null, JSONObject.NULL -> {}
            is JSONObject -> v.str("name").takeIf { it.isNotEmpty() }?.let { out.add(it) }
            else -> v.toString().takeIf { it.isNotEmpty() }?.let { out.add(it) }
        }
    }
    return out
}

fun JSONArray?.objs(): List<JSONObject> {
    if (this == null) return emptyList()
    val out = ArrayList<JSONObject>(length())
    for (i in 0 until length()) optJSONObject(i)?.let { out.add(it) }
    return out
}

/** A JSON object from pairs; null values become JSON null, lists become arrays. */
fun jo(vararg pairs: Pair<String, Any?>): JSONObject {
    val o = JSONObject()
    for ((k, v) in pairs) o.put(k, toJson(v))
    return o
}

fun ja(items: Iterable<Any?>): JSONArray {
    val a = JSONArray()
    for (v in items) a.put(toJson(v))
    return a
}

fun toJson(v: Any?): Any = when (v) {
    null -> JSONObject.NULL
    is JSONObject, is JSONArray, is String, is Boolean, is Int, is Long, is Double -> v
    is Float -> v.toDouble()
    is Number -> v.toDouble()
    is Map<*, *> -> JSONObject().also { o -> for ((k, x) in v) o.put(k.toString(), toJson(x)) }
    is Iterable<*> -> ja(v)
    is Array<*> -> ja(v.asList())
    else -> v.toString()
}

/** A deep copy (JSONObject has no clone). */
fun JSONObject.copy(): JSONObject = JSONObject(toString())
