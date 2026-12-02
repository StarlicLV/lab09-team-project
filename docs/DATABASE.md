# Схема бази даних

Застосунок використовує SQLite. Таблиці створюються автоматично при запуску зі `schema.sql`
(`CREATE TABLE IF NOT EXISTS`), початкові дані (8 товарів, 2 клієнти, 2 промокоди) додаються лише в порожню базу.
Файл бази: `data/database.db` (шлях задається змінною `DATABASE_PATH`).

## ER-діаграма

```mermaid
erDiagram
    customers ||--o{ orders : "робить"
    orders ||--|{ order_items : "містить"
    products ||--o{ order_items : "входить до"

    customers {
        integer id PK
        text name
        text phone UK
        text email
        text created_at
    }
    orders {
        integer id PK
        integer customer_id FK
        text status
        text address
        text comment
        real total
        text promo_code
        real discount
        text created_at
    }
    order_items {
        integer id PK
        integer order_id FK
        integer product_id FK
        integer quantity
        real price_at_order
    }
    products {
        integer id PK
        text name
        text description
        real price
        text category
        integer is_available
        text image
        text name_en
        text description_en
    }
    promo_codes {
        integer id PK
        text code UK
        integer discount_percent
        integer is_active
        text expires_at
        integer max_uses
        integer used_count
        real min_order_total
    }
    feedback {
        integer id PK
        text name
        text email
        text message
        text created_at
    }
```

`promo_codes` і `feedback` не мають зовнішніх ключів: код промокоду зберігається в замовленні текстом (`orders.promo_code`),
тому видалення промокоду не змінює старих замовлень.

## Таблиці

| Таблиця | Призначення | Обмеження |
|---|---|---|
| `products` | товари меню | `price >= 0`, `is_available` лише 0 або 1 |
| `customers` | клієнти | `phone` унікальний |
| `orders` | замовлення | `status` один із `new`, `preparing`, `delivering`, `done`, `cancelled`; клієнта із замовленнями видалити не можна |
| `order_items` | позиції замовлення | `quantity > 0`; позиції видаляються разом із замовленням, а товар, що є в замовленнях, видалити не можна |
| `promo_codes` | промокоди | `code` унікальний, знижка від 1 до 100 відсотків |
| `feedback` | відгуки | усі поля обовʼязкові |

## Зміни схеми (міграції)

`CREATE TABLE IF NOT EXISTS` не додає нових стовпців у вже існуючу таблицю, а база зберігається між запусками
(Docker volume, PythonAnywhere). Тому нові стовпці описуються в списку `MIGRATIONS` у `models.py`:
`init_db()` при кожному запуску перевіряє їх і виконує `ALTER TABLE ... ADD COLUMN`, якщо стовпця ще немає.
Дані при цьому не втрачаються. Нові таблиці та індекси достатньо дописати в `schema.sql`.

Стовпці `products.image`, `name_en`, `description_en` та `promo_codes.expires_at`, `max_uses`, `used_count`, `min_order_total`
додано в міграції для нових функцій (зображення, переклад, обмеження промокодів).
