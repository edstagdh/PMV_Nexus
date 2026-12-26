package com.pmvnexus.app.ui

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.text.ClickableText
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp

/** 4.4.0: the docs (Guide, Changelog) as simple Markdown: headings, lists, bold, code, links, tables as text. */
sealed interface MdBlock {
    data class Heading(val level: Int, val text: String) : MdBlock
    data class Para(val text: String) : MdBlock
    data class Item(val depth: Int, val text: String) : MdBlock
    data class Code(val text: String) : MdBlock
    data object Rule : MdBlock
}

fun parseMarkdown(src: String): List<MdBlock> {
    val out = ArrayList<MdBlock>()
    val lines = src.replace("\r\n", "\n").split("\n")
    var i = 0
    val para = StringBuilder()
    fun flush() { if (para.isNotBlank()) out += MdBlock.Para(para.toString().trim()); para.setLength(0) }
    while (i < lines.size) {
        val line = lines[i]
        val t = line.trim()
        when {
            t.startsWith("```") -> {
                flush()
                val code = StringBuilder()
                i++
                while (i < lines.size && !lines[i].trim().startsWith("```")) { code.appendLine(lines[i]); i++ }
                out += MdBlock.Code(code.toString().trimEnd())
            }
            t.startsWith("<!--") -> { flush(); while (i < lines.size && !lines[i].contains("-->")) i++ }
            t.startsWith("#") -> { flush(); val level = t.takeWhile { it == '#' }.length; out += MdBlock.Heading(level, t.drop(level).trim()) }
            t == "---" || t == "***" -> { flush(); out += MdBlock.Rule }
            t.startsWith("|") -> {
                flush()
                val table = StringBuilder()
                while (i < lines.size && lines[i].trim().startsWith("|")) {
                    val row = lines[i].trim()
                    if (!Regex("^\\|[\\s:|-]+\\|$").matches(row)) table.appendLine(row.trim('|').split("|").joinToString("  ·  ") { it.trim() })
                    i++
                }
                out += MdBlock.Code(table.toString().trimEnd())
                continue
            }
            Regex("^\\s*([-*+]|\\d+\\.)\\s+").containsMatchIn(line) -> {
                flush()
                val depth = (line.length - line.trimStart().length) / 2
                val text = StringBuilder(line.replace(Regex("^\\s*([-*+]|\\d+\\.)\\s+"), ""))
                while (i + 1 < lines.size && lines[i + 1].isNotBlank() && lines[i + 1].startsWith("  ") && !Regex("^\\s*([-*+]|\\d+\\.)\\s+").containsMatchIn(lines[i + 1])) {
                    i++; text.append(' ').append(lines[i].trim())
                }
                out += MdBlock.Item(depth, text.toString())
            }
            t.startsWith("<p") || t.startsWith("</p") || t.startsWith("<img") || t.startsWith("![") -> flush()
            t.isEmpty() -> flush()
            else -> para.append(t).append(' ')
        }
        i++
    }
    flush()
    return out
}

private val INLINE = Regex("\\*\\*(.+?)\\*\\*|`([^`]+)`|\\[([^\\]]+)]\\((https?://[^)\\s]+|[^)\\s]+)\\)|<(https?://[^>\\s]+)>|\\*([^*]+)\\*")

fun inlineMarkdown(text: String, link: Color): AnnotatedString = buildAnnotatedString {
    var pos = 0
    for (m in INLINE.findAll(text)) {
        append(text.substring(pos, m.range.first))
        val (bold, code, label, url) = listOf(m.groupValues[1], m.groupValues[2], m.groupValues[3], m.groupValues[4])
        when {
            bold.isNotEmpty() -> withStyle(SpanStyle(fontWeight = FontWeight.Bold)) { append(bold) }
            code.isNotEmpty() -> withStyle(SpanStyle(fontFamily = FontFamily.Monospace, background = link.copy(alpha = 0.12f))) { append(code) }
            label.isNotEmpty() -> {
                pushStringAnnotation("url", url)
                withStyle(SpanStyle(color = link, textDecoration = TextDecoration.Underline)) { append(label) }
                pop()
            }
            m.groupValues[5].isNotEmpty() -> {
                pushStringAnnotation("url", m.groupValues[5])
                withStyle(SpanStyle(color = link, textDecoration = TextDecoration.Underline)) { append(m.groupValues[5]) }
                pop()
            }
            m.groupValues[6].isNotEmpty() -> withStyle(SpanStyle(fontStyle = androidx.compose.ui.text.font.FontStyle.Italic)) { append(m.groupValues[6]) }
        }
        pos = m.range.last + 1
    }
    append(text.substring(pos))
}

@Suppress("DEPRECATION")
@Composable
fun MdView(block: MdBlock) {
    val context = LocalContext.current
    val link = MaterialTheme.colorScheme.primary
    @Composable
    fun Inline(text: String, style: androidx.compose.ui.text.TextStyle, modifier: Modifier = Modifier) {
        val a = inlineMarkdown(text, link)
        ClickableText(a, style = style.copy(color = MaterialTheme.colorScheme.onSurface), modifier = modifier) { off ->
            a.getStringAnnotations("url", off, off).firstOrNull()?.let { ann ->
                if (ann.item.startsWith("http")) runCatching { context.startActivity(android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(ann.item))) }
            }
        }
    }
    when (block) {
        is MdBlock.Heading -> Text(block.text, style = when (block.level) { 1 -> MaterialTheme.typography.headlineSmall; 2 -> MaterialTheme.typography.titleLarge; 3 -> MaterialTheme.typography.titleMedium; else -> MaterialTheme.typography.titleSmall },
            color = if (block.level <= 2) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurface, modifier = Modifier.padding(top = if (block.level <= 2) 18.dp else 10.dp, bottom = 4.dp))
        is MdBlock.Para -> Inline(block.text, MaterialTheme.typography.bodyMedium, Modifier.padding(vertical = 4.dp))
        is MdBlock.Item -> Row(Modifier.padding(start = (block.depth * 16).dp, top = 2.dp, bottom = 2.dp)) {
            Text("•", modifier = Modifier.width(14.dp), color = MaterialTheme.colorScheme.primary)
            Inline(block.text, MaterialTheme.typography.bodyMedium)
        }
        is MdBlock.Code -> Text(block.text, fontFamily = FontFamily.Monospace, style = MaterialTheme.typography.bodySmall,
            modifier = Modifier.padding(vertical = 6.dp))
        MdBlock.Rule -> Divider()
    }
}

@Composable
fun MarkdownColumn(blocks: List<MdBlock>) = Column { blocks.forEach { MdView(it) } }
