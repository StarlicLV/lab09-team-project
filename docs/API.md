# Документація REST API

Повний інтерактивний опис з можливістю виконувати запити: сторінка `/apidocs/` (Swagger UI).
Усі відповіді мають формат JSON. Помилки мають єдиний вигляд: `{"error": "...", "status": 404, "details": {...}}`
(`details` є лише в помилках валідації: назва поля та повідомлення). API не потребує входу.

## Версії

- **v1:** базові операції (CRUD).
- **v2:** відповіді у форматі `{"data": ..., "meta": {...}}`, пагінація (`page`, `per_page`), сортування й фільтри.

## Коди відповідей

| Код | Значення |
|---|---|
| 200 | успішно |
| 201 | створено (адреса нового запису в заголовку `Location`) |
| 204 | видалено, тіла відповіді немає |
| 400 | некоректні дані або параметри |
| 404 | запис або адреса не знайдені |
| 405 | метод не дозволений |
| 409 | конфлікт (дубль, видалення запису, що використовується) |
| 415 | тіло запиту не є JSON |
| 500 | внутрішня помилка сервера |

## Endpoints

| Метод | Адреса | Призначення |
|---|---|---|
| GET | `/api/v1/customers` | Список клієнтів |
| POST | `/api/v1/customers` | Створити клієнта |
| GET | `/api/v1/customers/<customer_id>` | Отримати клієнта за id |
| PUT | `/api/v1/customers/<customer_id>` | Повністю замінити дані клієнта (PUT) |
| PATCH | `/api/v1/customers/<customer_id>` | Частково оновити клієнта (PATCH) |
| DELETE | `/api/v1/customers/<customer_id>` | Видалити клієнта |
| GET | `/api/v1/customers/<customer_id>/orders` | Замовлення клієнта |
| GET | `/api/v1/orders` | Список замовлень |
| POST | `/api/v1/orders` | Створити замовлення (з необовʼязковим промокодом) |
| GET | `/api/v1/orders/<order_id>` | Одне замовлення з позиціями |
| PATCH | `/api/v1/orders/<order_id>/status` | Змінити статус замовлення |
| GET | `/api/v1/products` | Список товарів |
| POST | `/api/v1/products` | Створити товар |
| GET | `/api/v1/products/<product_id>` | Отримати товар за ідентифікатором |
| PUT | `/api/v1/products/<product_id>` | Повністю замінити товар |
| PATCH | `/api/v1/products/<product_id>` | Частково оновити товар (лише передані поля) |
| DELETE | `/api/v1/products/<product_id>` | Видалити товар |
| GET | `/api/v1/products/categories` | Список категорій товарів |
| GET | `/api/v2/customers` | Список клієнтів із пагінацією, пошуком і сортуванням |
| GET | `/api/v2/customers/<customer_id>` | Картка клієнта з замовленнями та сумою витрат |
| GET | `/api/v2/products` | Список товарів із пагінацією, сортуванням і фільтрами |
| GET | `/api/v2/products/<product_id>` | Отримати товар (формат v2: дані в полі data) |

Також доступні `GET /api` (перелік версій) і `GET /health` (перевірка працездатності, використовується Docker).

## Приклади запитів і відповідей

### GET /api/v1/products

Список товарів (показано перший запис)

Код відповіді: **200**

```json
{
  "count": 8,
  "products": [
    {
      "category": "Кава",
      "description": "Класичний міцний еспресо.",
      "id": 1,
      "is_available": true,
      "name": "Еспресо",
      "price": 45.0
    }
  ]
}
```

### POST /api/v1/products

Створення товару. Тіло запиту: {"name": "Лате", "price": 70, "category": "Кава", "description": "Кава з молоком"}

Код відповіді: **201**

```json
{
  "category": "Кава",
  "description": "Кава з молоком",
  "id": 9,
  "is_available": true,
  "name": "Лате",
  "price": 70.0
}

Заголовок Location: /api/v1/products/9
```

### POST /api/v1/products (помилка валідації)

Некоректні дані

Код відповіді: **400**

```json
{
  "details": {
    "category": "Поле обовʼязкове",
    "name": "Поле не може бути порожнім",
    "price": "Має бути числом не менше 0"
  },
  "error": "Помилка валідації даних",
  "status": 400
}
```

### GET /api/v1/products/9999

Неіснуючий товар

Код відповіді: **404**

```json
{
  "error": "Товар не знайдено",
  "status": 404
}
```

### GET /api/v2/products?per_page=2&sort=-price

Версія 2: пагінація й сортування

Код відповіді: **200**

```json
{
  "data": [
    {
      "category": "Десерти",
      "description": "Вершковий чізкейк з ягідним соусом.",
      "id": 4,
      "is_available": true,
      "name": "Чізкейк",
      "price": 95.0
    },
    {
      "category": "Десерти",
      "description": "Вершкова панна-кота з ягідним соусом.",
      "id": 6,
      "is_available": true,
      "name": "Панна-кота",
      "price": 85.0
    }
  ],
  "meta": {
    "page": 1,
    "pages": 5,
    "per_page": 2,
    "total": 9
  }
}
```

### POST /api/v1/orders

Створення замовлення з промокодом. Тіло запиту: {"customer_id": 1, "address": "Луцьк, вул. Лесі Українки 1", "promo_code": "SWEET10", "items": [{"product_id": 4, "quantity": 2}]}

Код відповіді: **201**

```json
{
  "address": "Луцьк, вул. Лесі Українки 1",
  "comment": "",
  "created_at": "2026-12-02 04:40:26",
  "customer_id": 1,
  "customer_name": "Олена Коваль",
  "discount": 19.0,
  "id": 1,
  "items": [
    {
      "line_total": 190.0,
      "name": "Чізкейк",
      "price_at_order": 95.0,
      "product_id": 4,
      "quantity": 2
    }
  ],
  "promo_code": "SWEET10",
  "status": "new",
  "total": 171.0
}
```

### GET /api/v2/customers?per_page=1

Клієнти з пагінацією

Код відповіді: **200**

```json
{
  "data": [
    {
      "created_at": "2026-12-02 04:40:26",
      "email": null,
      "id": 2,
      "name": "Іван Петренко",
      "orders_count": 0,
      "phone": "+380672223344"
    }
  ],
  "meta": {
    "page": 1,
    "pages": 2,
    "per_page": 1,
    "total": 2
  }
}
```
