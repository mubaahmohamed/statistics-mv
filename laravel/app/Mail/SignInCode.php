<?php

namespace App\Mail;

use Illuminate\Mail\Mailable;
use Illuminate\Mail\Mailables\Content;
use Illuminate\Mail\Mailables\Envelope;

/** The 6-digit code for signing in to the admin portal (Admin\AuthController). Plain text only. */
class SignInCode extends Mailable
{
    public function __construct(public string $code)
    {
    }

    public function envelope(): Envelope
    {
        return new Envelope(subject: 'Your statistics.mv admin sign-in code');
    }

    public function content(): Content
    {
        return new Content(text: 'admin.mail-code', with: ['code' => $this->code]);
    }
}
